CREATE DATABASE IF NOT EXISTS testing_gateway;
CREATE USER IF NOT EXISTS 'gateway_test'@'%' IDENTIFIED BY 'gateway_test';
GRANT ALL PRIVILEGES ON `testing\_gateway`.* TO 'gateway_test'@'%';
GRANT ALL PRIVILEGES ON `testing\_gateway\_test\_%`.* TO 'gateway_test'@'%';
