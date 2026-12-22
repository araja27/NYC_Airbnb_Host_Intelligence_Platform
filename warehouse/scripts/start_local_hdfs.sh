#!/usr/bin/env bash
# Start a disposable single-node HDFS service on this computer for the project.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYSPARK_PYTHON="${PYSPARK_PYTHON:-$PROJECT_ROOT/.venv/bin/python}"
LOCAL_HDFS_PORT="${LOCAL_HDFS_PORT:-19000}"
RUNTIME="$PROJECT_ROOT/data/processed/local-hdfs"

if [[ ! "$LOCAL_HDFS_PORT" =~ ^[0-9]{4,5}$ ]] || (( 10#$LOCAL_HDFS_PORT < 1024 || 10#$LOCAL_HDFS_PORT > 65535 )); then
  printf '%s\n' 'LOCAL_HDFS_PORT must be an unprivileged TCP port from 1024 to 65535.' >&2
  exit 2
fi

SPARK_JARS="$("$PYSPARK_PYTHON" -c 'import pathlib, pyspark; print(pathlib.Path(pyspark.__file__).parent / "jars")')"
HADOOP_VERSION=3.4.1
if [[ ! -r "$SPARK_JARS/hadoop-client-api-$HADOOP_VERSION.jar" ]]; then
  printf 'This launcher needs PySpark with the Hadoop %s client jars.\n' "$HADOOP_VERSION" >&2
  exit 2
fi

umask 077
mkdir -p "$RUNTIME"
fetch_jar() {
  local relative="$1"
  local name="${relative##*/}"
  if [[ ! -s "$RUNTIME/$name" ]]; then
    local pending
    pending="$(mktemp "$RUNTIME/download.XXXXXXXX")"
    curl --fail --silent --show-error --retry 2 --max-time 120 \
      "https://repo.maven.apache.org/maven2/$relative" -o "$pending"
    mv "$pending" "$RUNTIME/$name"
  fi
}

fetch_jar "org/apache/hadoop/hadoop-client-minicluster/$HADOOP_VERSION/hadoop-client-minicluster-$HADOOP_VERSION.jar"
fetch_jar "junit/junit/4.13.2/junit-4.13.2.jar"
fetch_jar "org/hamcrest/hamcrest-core/1.3/hamcrest-core-1.3.jar"

temporary_root="${TMPDIR:-/tmp}"
AIRBNB_HDFS_WORKDIR="$(mktemp -d "${temporary_root%/}/airbnb-hdfs.XXXXXXXX")"
export AIRBNB_HDFS_WORKDIR LOCAL_HDFS_PORT
CLASSPATH="$(
  printf '%s:' "$RUNTIME"/hadoop-client-minicluster-*.jar "$RUNTIME"/junit-*.jar "$RUNTIME"/hamcrest-core-*.jar
  printf '%s:' "$SPARK_JARS"/*.jar
)"

printf 'HDFS blocks and metadata for this run: %s\n' "$AIRBNB_HDFS_WORKDIR"
JSHELL=jshell
if [[ -n "${JAVA_HOME:-}" ]]; then
  JSHELL="$JAVA_HOME/bin/jshell"
fi

# The NameNode and DataNode share one local JVM. Every exposed port binds only
# to loopback, and a fresh working directory protects earlier runs.
exec "$JSHELL" --feedback silent --class-path "${CLASSPATH%:}" - <<'JAVA'
import java.util.concurrent.CountDownLatch;
import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.hdfs.MiniDFSCluster;
void startLocalHdfs() throws Exception {
    org.apache.logging.log4j.core.config.Configurator.setRootLevel(org.apache.logging.log4j.Level.INFO);
    var conf = new Configuration();
    conf.set(MiniDFSCluster.HDFS_MINIDFS_BASEDIR, System.getenv("AIRBNB_HDFS_WORKDIR"));
    conf.set("dfs.namenode.rpc-bind-host", "127.0.0.1");
    conf.set("dfs.namenode.http-address", "127.0.0.1:0");
    conf.set("dfs.datanode.address", "127.0.0.1:0");
    conf.set("dfs.datanode.http.address", "127.0.0.1:0");
    conf.set("dfs.datanode.ipc.address", "127.0.0.1:0");
    conf.set("dfs.datanode.hostname", "127.0.0.1");
    conf.setInt("dfs.namenode.safemode.extension", 0);
    conf.setInt("dfs.namenode.safemode.min.datanodes", 1);
    conf.setInt("dfs.replication", 1);
    int port = Integer.parseInt(System.getenv("LOCAL_HDFS_PORT"));
    var cluster = new MiniDFSCluster.Builder(conf)
        .nameNodePort(port).numDataNodes(1).checkDataNodeAddrConfig(true)
        .checkDataNodeHostConfig(true).build();
    Runtime.getRuntime().addShutdownHook(new Thread(cluster::shutdown));
    cluster.waitActive();
    var fs = cluster.getFileSystem();
    var probe = new Path("/airbnb/_hdfs_ready");
    try (var out = fs.create(probe, false)) { out.writeUTF("airbnb-hdfs-ready"); }
    try (var in = fs.open(probe)) {
        if (!"airbnb-hdfs-ready".equals(in.readUTF())) {
            throw new IllegalStateException("HDFS read/write probe did not match");
        }
    }
    System.out.println("HDFS_READY=" + fs.getUri() + "/airbnb");
    System.out.flush();
    new CountDownLatch(1).await();
}
try { startLocalHdfs(); } catch (Throwable error) { error.printStackTrace(); System.exit(1); }
/exit
JAVA
