## Tool:

1. database: postgreSQL
2. generate password hash: bcrypt
3. programming language: python

## Initial data:

generate by: GPT
- condition:
(1) all of female candidate's military status should be '免役'
(2) all candidate should be graduated from university
(3) candidate who need to conflict of interest should less than 1% of the amount ofcandidate due to simulation of real situation
- number of candidate: 1000
- number of admin user: 3
- number of subject: 13 (defined by ourselves)

## File structure:

- database/schema.sql
- scripts/'02_import_accounts_bcrypt.py', '03_import_related_data.py', '04_verify_import.sql'
- data/test_credentials/'Admin_Passwords_Training.csv', 'Admin_Passwords_Training.csv'
- data/photos
- data/'Application_COI_Declaration.csv', 'Candidate_CTE.csv', 'Candidate_Education.csv', 'Candidate_Experience.csv', 'Candidate_Profile.csv', 'Exam_Application.csv', 'Exam_Session.csv', 'Session_Subject_Quota.csv', 'Teacher_Certificate.csv'
       
## Folder Description

- `database/`: Contains the PostgreSQL database schema.
- `scripts/`: Contains Python scripts for importing data and SQL queries for verifying the imported records.
- `data/`: Contains synthetic CSV datasets and photos for testing the teacher recruitment system.
- `data/test_credentials/`: Contains fictional candidate and administrator passwords for development and testing only.

## Data Import Order

1. Execute `database/schema.sql` to create the database tables.
2. Ensure that all 13 subjects have been inserted into SUBJECT.
3. Run `02_import_accounts_bcrypt.py --all` to create the test accounts with bcrypt hashes.
4. Run `03_import_related_data.py --check` to inspect the CSV files.
5. On a fresh database, run `03_import_related_data.py --commit` to import the remaining data.
6. Execute `04_verify_import.sql` to verify the imported records.
