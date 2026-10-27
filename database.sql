-- Active: 1773502807532@@localhost@3306@unirag_db

CREATE DATABASE IF NOT EXISTS uniRAG_DB;

-- Use Database
USE uniRAG_DB;

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
SELECT * FROM users;

SELECT * FROM auth_user;

SELECT * FROM accounts_profile;