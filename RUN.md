# Run the Streamlit application

[Overview](README.md) · [Warehouse setup](warehouse/) · [Concierge setup](concierge/)

If you only want to explore the code, run `python demo.py`. For the full app, supply a populated analytical MySQL schema, a running ChromaDB HTTP service with both collections, and OpenAI access. The app queries those services directly. Spark and MongoDB are used during preparation.

## 1. Prepare the app environment

From the repository root in Bash, use Python 3.11 or 3.12. Keep the warehouse environment separate.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p certs
cp -n .streamlit/parameters.example.toml .streamlit/parameters.toml
```

In Windows PowerShell, use `.\.venv\Scripts\Activate.ps1` for activation, `New-Item -ItemType Directory -Force certs` for the directory and `Copy-Item .streamlit/parameters.example.toml .streamlit/parameters.toml` only if the destination is absent.

## 2. Configure private settings

- Put the trusted MySQL CA bundle at `certs/global-bundle.pem`. For RDS, use the [AWS public CA bundle](https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem). Use the server hostname matching the certificate.
- Edit the private copy of [the template](.streamlit/parameters.example.toml). Use a read-only warehouse account. Set the ChromaDB host relative to the **app server**. The default assumes the server and ChromaDB share a machine.
- For generated answers, add your OpenAI API key in the private file and set `OPENAI_MODEL` to an available Chat Completions model in the launching terminal. Use `export OPENAI_MODEL='your-model-id'` in Bash or `$env:OPENAI_MODEL='your-model-id'` in PowerShell. The question and retrieved excerpts are sent to the model and requests may incur charges.

Keep credentials and private keys out of Git. The [ignore rules](.gitignore) cover local settings, certificates, generated data and environments.

## 3. Check services and launch

```bash
python check_connections.py
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Read the seven checks in the terminal. The reference warehouse had 10,920,077 listing-nights, 999,099 reviews, 29,918 listings, 3,107 Superhosts and 13,041 other hosts. ChromaDB had 29,917 listing documents and 998,658 review documents. Other snapshots can differ. The checks do not test the model.

Visit [the local app](http://127.0.0.1:8501). Try a borough filter, inspect a listing, ask the concierge about a review theme and check the evidence IDs. Open Warehouse Analytics to verify the SQL views.

## Original AWS deployment

The project used a private EC2 instance for Streamlit and ChromaDB after cross-VPC timeouts. The analytical warehouse stayed on RDS. The existing vector store was transferred to the shared instance. No cloud resources are provisioned by this repository.

To access your own EC2 deployment, run the app command on the server. From a separate local terminal with authorized SSH access, replace the example login and hostname.

```bash
ssh -N -L 8502:127.0.0.1:8501 user@your-ec2-host
```

Open [the forwarded app](http://localhost:8502). Leave both processes running. Closing the tunnel ends that browser connection. Stopping the foreground Streamlit process stops the app.
