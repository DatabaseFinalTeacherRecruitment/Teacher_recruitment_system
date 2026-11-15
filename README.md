1.Tool:

&#x09;(1)database: postgreSQL

&#x09;(2)generate password hash: bcrypt

&#x09;	programming language: Python

2.Initial data:

&#x09;(1)generate by: GPT

&#x09;	condition:

&#x09;	a. all of female candidate's military status should be '免役'

&#x09;	b. all candidate should be graduated from university

&#x09;	c. candidate who need to conflict of interest should less than 1% of the amount of 			    candidate due to simulation of real situation

&#x09;(2)number of candidate: 1000

&#x09;(3)number of admin user: 3

&#x09;(4)number of subject: 13 (defined by ourselves)

3.file structure:
    |_database
    |   |_schema.sql
    |_scripts
    |   |_02_import_accounts_bcrypt.py
    |   |_03_import_related_data.py
    |   |_04_verify_import.sql
    |_data
        |_test_credentials
        |   |_Admin_Passwords_Training.csv
        |   |_Admin_Passwords_Training.csv
        |_Application_COI_Declaration.csv
        |_Candidate_CTE.csv
        |_Candidate_Education.csv
        |_Candidate_Experience.csv
        |_Candidate_Profile.csv
        |_Exam_Application.csv
        |_Exam_Session.csv
        |_Session_Subject_Quota.csv
        |_Teacher_Certificate.csv

