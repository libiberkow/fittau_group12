-- FITTAU - יצירת בסיס הנתונים (DDL)
-- להריץ ראשון. שימו לב: הקובץ מוחק את FITTAU אם הוא כבר קיים ובונה אותו מחדש.

DROP SCHEMA IF EXISTS FITTAU;
CREATE SCHEMA FITTAU;
USE FITTAU;

-- מתאמן
CREATE TABLE Trainees (
  Trainee_ID CHAR(9) NOT NULL,
  Email VARCHAR(100) NOT NULL UNIQUE,
  F_Name VARCHAR(45) NOT NULL,
  L_Name VARCHAR(45) NOT NULL,
  Phone VARCHAR(45) NOT NULL,
  Bdate DATE NOT NULL,
  Password VARCHAR(255) NOT NULL,
  City VARCHAR(45) NOT NULL,
  Street VARCHAR(45) NOT NULL,
  House_Number VARCHAR(45) NOT NULL,
  Registration_Date DATE NOT NULL,
  Health_Declaration INT NOT NULL DEFAULT 0,
  Approved INT NOT NULL DEFAULT 0,
  PRIMARY KEY (Trainee_ID));

-- מנהל
CREATE TABLE Managers (
  Manager_ID CHAR(9) NOT NULL,
  Email VARCHAR(100) NOT NULL UNIQUE,
  F_Name VARCHAR(45) NOT NULL,
  L_Name VARCHAR(45) NOT NULL,
  Phone VARCHAR(45) NOT NULL,
  Bdate DATE NOT NULL,
  Password VARCHAR(255) NOT NULL,
  PRIMARY KEY (Manager_ID));

-- מסלול מנוי
CREATE TABLE Plans (
  Plan_Name VARCHAR(45) NOT NULL,
  Duration_Months INT NOT NULL,
  Price DECIMAL(8,2) NOT NULL,
  PRIMARY KEY (Plan_Name));

-- מועד קבוע
CREATE TABLE Slots (
  Slot_ID INT NOT NULL,
  Slot_Type VARCHAR(45) NOT NULL,
  Week_Day INT NOT NULL,
  Start_Time TIME NOT NULL,
  PRIMARY KEY (Slot_ID),
  UNIQUE (Week_Day, Start_Time));

-- מאמן
CREATE TABLE Trainers (
  Trainer_ID CHAR(9) NOT NULL,
  F_Name VARCHAR(45) NOT NULL,
  L_Name VARCHAR(45) NOT NULL,
  Phone VARCHAR(45) NOT NULL,
  Bdate DATE NOT NULL,
  Removal_Date DATE,
  PRIMARY KEY (Trainer_ID));

-- סוג אימון מיוחד
CREATE TABLE Special_Types (
  Special_Name VARCHAR(45) NOT NULL,
  Difficulty INT NOT NULL,
  Max_Participants INT NOT NULL,
  Price DECIMAL(8,2) NOT NULL,
  PRIMARY KEY (Special_Name));

-- רכישת מנוי
CREATE TABLE Purchases (
  Purchase_ID INT NOT NULL AUTO_INCREMENT,
  Purchase_Time DATETIME NOT NULL,
  Amount_Paid DECIMAL(8,2) NOT NULL,
  Start_Date DATE NOT NULL,
  Trainee_ID CHAR(9) NOT NULL,
  Plan_Name VARCHAR(45) NOT NULL,
  PRIMARY KEY (Purchase_ID),
  FOREIGN KEY (Trainee_ID) REFERENCES Trainees(Trainee_ID),
  FOREIGN KEY (Plan_Name) REFERENCES Plans(Plan_Name));

-- מאמן מוסמך לסוג אימון מיוחד
CREATE TABLE Certifications (
  Special_Name VARCHAR(45) NOT NULL,
  Trainer_ID CHAR(9) NOT NULL,
  PRIMARY KEY (Special_Name, Trainer_ID),
  FOREIGN KEY (Special_Name) REFERENCES Special_Types(Special_Name),
  FOREIGN KEY (Trainer_ID) REFERENCES Trainers(Trainer_ID));

-- אימון
CREATE TABLE Sessions (
  Session_Date DATE NOT NULL,
  Slot_ID INT NOT NULL,
  Trainer_ID CHAR(9) NOT NULL,
  Manager_ID CHAR(9) NOT NULL,
  Special_Name VARCHAR(45),
  PRIMARY KEY (Session_Date, Slot_ID),
  FOREIGN KEY (Slot_ID) REFERENCES Slots(Slot_ID),
  FOREIGN KEY (Trainer_ID) REFERENCES Trainers(Trainer_ID),
  FOREIGN KEY (Manager_ID) REFERENCES Managers(Manager_ID),
  FOREIGN KEY (Special_Name) REFERENCES Special_Types(Special_Name));

-- מתאמן נרשם לאימון
CREATE TABLE Registrations (
  Session_Date DATE NOT NULL,
  Slot_ID INT NOT NULL,
  Trainee_ID CHAR(9) NOT NULL,
  Registration_Time DATETIME NOT NULL,
  Is_Paid INT NOT NULL DEFAULT 0,
  Amount_Paid DECIMAL(8,2) NOT NULL DEFAULT 0,
  Cancel_Time DATETIME,
  PRIMARY KEY (Session_Date, Slot_ID, Trainee_ID),
  FOREIGN KEY (Session_Date, Slot_ID) REFERENCES Sessions(Session_Date, Slot_ID),
  FOREIGN KEY (Trainee_ID) REFERENCES Trainees(Trainee_ID));
