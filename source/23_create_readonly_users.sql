CREATE USER 'warehouse_reader'@'localhost'
IDENTIFIED BY RANDOM PASSWORD
REQUIRE SSL;

GRANT SELECT, SHOW VIEW ON airbnb_nyc.*
TO 'warehouse_reader'@'localhost';

CREATE USER 'document_reader'@'localhost'
IDENTIFIED BY RANDOM PASSWORD
REQUIRE SSL;

GRANT SELECT, SHOW VIEW ON airbnb_nyc.*
TO 'document_reader'@'localhost';

SHOW GRANTS FOR 'warehouse_reader'@'localhost';

SHOW GRANTS FOR 'document_reader'@'localhost';