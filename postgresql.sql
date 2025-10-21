-- ================================
-- DATABASE: Leave Management System
-- ================================

-- Drop existing tables if you’re re-running this
DROP TABLE IF EXISTS leave_request, leave_type, employee, department, role, admin CASCADE;

-- Departments
CREATE TABLE department (
    dept_id SERIAL PRIMARY KEY,
    dept_name VARCHAR(100) NOT NULL
);

-- Roles
CREATE TABLE role (
    role_id SERIAL PRIMARY KEY,
    role_name VARCHAR(100) NOT NULL
);

-- Employees
CREATE TABLE employee (
    emp_id SERIAL PRIMARY KEY,
    emp_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(100) NOT NULL,
    dept_id INT REFERENCES department(dept_id) ON DELETE SET NULL,
    role_id INT REFERENCES role(role_id) ON DELETE SET NULL,
    joining_date DATE DEFAULT CURRENT_DATE
);

-- Leave Types
CREATE TABLE leave_type (
    leave_type_id SERIAL PRIMARY KEY,
    leave_name VARCHAR(100) NOT NULL,
    max_days INT DEFAULT 10
);

-- Leave Requests
CREATE TABLE leave_request (
    leave_id SERIAL PRIMARY KEY,
    emp_id INT REFERENCES employee(emp_id) ON DELETE CASCADE,
    leave_type_id INT REFERENCES leave_type(leave_type_id),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    reason TEXT,
    status VARCHAR(20) DEFAULT 'Pending',
    applied_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Admins
CREATE TABLE admin (
    admin_id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL
);

-- Sample Data
INSERT INTO department (dept_name) VALUES
('Engineering'), ('Human Resources'), ('Finance');

INSERT INTO role (role_name) VALUES
('Developer'), ('Manager'), ('HR');

INSERT INTO employee (emp_name, email, password, dept_id, role_id)
VALUES
('Alice Johnson', 'alice@example.com', '4e40e8ffe0ee32fa53e139147ed559229a5930f89c2204706fc174beb36210b3', 1, 1),
('Bob Smith', 'bob@example.com', 'ba202b1a1b2c1b9b8b6ff1571318dd43259c59e86cdc006e7b1c1ffad901d6c6', 2, 3);

INSERT INTO leave_type (leave_name, max_days) VALUES
('Sick Leave', 5), ('Casual Leave', 10);

INSERT INTO admin (username, password) VALUES
('admin', '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9');
