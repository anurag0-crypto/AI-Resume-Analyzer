Sample test data for the AI Resume Analyzer

Five fictional resumes, each paired with a specific job description, covering five
different roles so you can test most of the app's features with realistic data.

1. Priyanka Nair, GenAI Agentic AI Engineer, resumes/priyanka_nair_genai_engineer.pdf
   Paired with job_descriptions/1_junior_genai_engineer_nimbusai_labs.txt
   A strong resume with real RAG and multi agent projects. Good for a high job
   description match score.

2. Rohan Verma, Data Scientist, resumes/rohan_verma_data_scientist.pdf
   Paired with job_descriptions/2_data_scientist_entry_level_ledgerly.txt
   A strong resume with a deployed model and a Kaggle result.

3. Ananya Iyer, Frontend Developer, resumes/ananya_iyer_frontend_developer.pdf
   Paired with job_descriptions/3_frontend_developer_pinboard_labs.txt
   A strong resume with React, TypeScript, and a Figma to code project.

4. Sameer Khan, Data Analyst, resumes/sameer_khan_data_analyst.pdf
   Paired with job_descriptions/4_business_data_analyst_northfield_retail.txt
   Written deliberately weak on purpose. Vague bullets, no numbers, cliche
   skills like hardworking and team player, no links. Use this one to see the
   Critique tab, the red flags, and the Resume Roast actually catch something
   real, instead of testing on a resume that already has nothing wrong with it.

5. Divya Menon, Backend Developer, resumes/divya_menon_backend_developer.pdf
   Paired with job_descriptions/5_backend_developer_cartwheel_logistics.txt
   No internship yet, and lists Docker as a skill with no project that actually
   uses it. Good for testing the skill gap and skill coverage features, since
   the gap between a claimed skill and real evidence is the interesting case.

Suggested ways to test the app

Upload one resume in the Analyze tab and paste its matching job description in
the optional box to see the job description match score.

Upload Sameer's resume without a job description and check the Critique
section, the red flags, and try the Resume Roast tab.

Upload Divya's resume and check the skill coverage chart. Docker should show
up as a weaker or unproven skill despite being listed.

Go to the Recruiter Dashboard tab, upload all five resumes at once, paste any
one job description, and see them ranked against each other.

These are all fictional people. Names, companies, and details were made up for
testing only.
