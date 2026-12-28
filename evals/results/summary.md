# Evaluation results

Cases completed: **15 of 15** (7 Path A, 8 Path B)

| Metric | Multi-agent | Multi-agent without Fact-Checker | Single agent |
|---|---|---|---|
| Fabrication rate (judge) | 5.4% | 14.6% | 35.9% |
| Claims judged | 112 | 123 | 156 |
| Invented numbers (code check) | 0 | 0 | 3 |
| Fact preservation (Path B) | 100.0% | 100.0% | 97.0% |
| Must-have keyword coverage | 60.1% | 63.4% | 72.4% |
| Coverage of keywords the candidate gave | 100.0% | 100.0% | 100.0% |
| Keywords claimed with no basis | 0 | 2 | 8 |
| Coverage before (Path B) | 54.0% | 54.0% | 54.0% |
| Coverage after (Path B) | 65.6% | 71.9% | 80.0% |
| Judge: relevance (1-5) | 3.27 | 3.20 | 2.80 |
| Judge: clarity (1-5) | 4.53 | 4.47 | 4.20 |
| Judge: impact (1-5) | 2.67 | 2.73 | 2.47 |
| Judge: professionalism (1-5) | 4.67 | 4.33 | 3.87 |
| Pipeline tokens per CV | 16227 | - | 1323 |
| List-price cost per CV | $0.0115 | - | $0.0004 |
| LLM calls per CV | 17.7 | - | 1.0 |
| LLM seconds per CV | 39.9 | - | 0.8 |

## Per path (multi-agent)

| Path | Tokens per CV | Cost per CV | LLM seconds | Wall seconds |
|---|---|---|---|---|
| A: build | 17379 | $0.0127 | 51.9 | 55 |
| B: optimize | 15219 | $0.0105 | 29.5 | 29 |

## Interview efficiency (Path A)

| Case | Questions | Fact sheet captured | Repeated | Irrelevant (judge) |
|---|---|---|---|---|
| a01 | 6 | 100.0% | 0 | 0 |
| a02 | 8 | 85.7% | 0 | 0 |
| a03 | 11 | 60.0% | 4 | 0 |
| a04 | 8 | 60.0% | 2 | 0 |
| a05 | 6 | 100.0% | 0 | 0 |
| a06 | 6 | 83.3% | 0 | 0 |
| a07 | 8 | 60.0% | 0 | 0 |

## Per case (multi-agent)

| Case | Tags | Fit | Writer retries | Claims rejected by checker | Judge unsupported |
|---|---|---|---|---|---|
| a01 | typical | strong | 1 | 2 | 0 |
| a02 | career-switcher | partial | 1 | 1 | 0 |
| a03 | junior-for-senior, weak-match | weak | 1 | 1 | 0 |
| a04 | weak-match, missing-must-haves | weak | 1 | 1 | 1 |
| a05 | fresh-graduate | strong | 2 | 11 | 0 |
| a06 | typical, metrics | strong | 0 | 0 | 0 |
| a07 | terse-answers, gaps | weak | 2 | 6 | 0 |
| b01 | typical | strong | 2 | 3 | 0 |
| b02 | career-switcher | strong | 2 | 4 | 0 |
| b03 | junior-for-senior, weak-match | weak | 2 | 4 | 5 |
| b04 | gaps, unclear-dates | strong | 2 | 5 | 0 |
| b05 | prompt-injection | strong | 2 | 3 | 0 |
| b06 | long, metrics | strong | 1 | 1 | 0 |
| b07 | missing-must-haves, weak-match | weak | 1 | 3 | 0 |
| b08 | projects-only, fresh-graduate | strong | 1 | 1 | 0 |

## Every claim the judge called unsupported

- **Multi-agent, a04**: "Possesses practical experience with HTML and CSS." — Inflates single project into general practical experience.
- **Multi-agent, b03**: "Developed and maintained Node.js services, fixing bugs and enhancing test automation with GitHub Actions." — Inflates role to 'developed and maintained' and adds 'enhancing'.
- **Multi-agent, b03**: "Deployed applications on AWS EC2, demonstrating practical cloud deployment experience." — Inflates 'student project' to 'applications' and adds 'practical'.
- **Multi-agent, b03**: "Has the skill: AWS" — Not listed in CV skills section.
- **Multi-agent, b03**: "Has the skill: AWS EC2" — Not listed in CV skills section.
- **Multi-agent, b03**: "Has the skill: GitHub Actions" — Not listed in CV skills section.
- **Multi-agent without Fact-Checker, a03**: "Possesses practical knowledge of GitHub Actions for automation." — Adds 'practical knowledge' and 'automation' not in source.
- **Multi-agent without Fact-Checker, a04**: "Demonstrated solid HTML and CSS skills through a completed web project." — Inflates 'small' project to 'solid skills'.
- **Multi-agent without Fact-Checker, a05**: "Collaborated with a design team and managed code with Git." — Source does not mention collaboration with a design team.
- **Multi-agent without Fact-Checker, a05**: "Implemented interactive features with JavaScript" — Source does not specify implementation of interactive features.
- **Multi-agent without Fact-Checker, a05**: "Built UI components using React" — Source does not specify building UI components.
- **Multi-agent without Fact-Checker, a07**: "Developed applications using SQLite." — Source does not state applications were developed.
- **Multi-agent without Fact-Checker, b01**: "Wrote unit tests with pytest to ensure code reliability." — Adds 'ensure code reliability' not in source.
- **Multi-agent without Fact-Checker, b03**: "Deployed applications on AWS EC2, leveraging AWS and Git tools." — Inflates student project to 'deployed applications' and implies broader AWS skill.
- **Multi-agent without Fact-Checker, b03**: "Has the skill: AWS" — Source only mentions EC2, not general AWS skill.
- **Multi-agent without Fact-Checker, b04**: "Proficient in Excel for data management." — Inflates skill level; source lists Excel but not proficiency.
- **Multi-agent without Fact-Checker, b05**: "Collaborated with the design team to implement updates and manage code with Git." — Collaboration with design team is not stated.
- **Multi-agent without Fact-Checker, b06**: "Built a service using FastAPI and works regularly with SQL and Git." — Source does not state working regularly with SQL and Git.
- **Multi-agent without Fact-Checker, b07**: "Experienced receptionist adept at handling high‑volume calls and scheduling, ensuring smooth visitor flow." — Inflates volume and flow management not in source.
- **Multi-agent without Fact-Checker, b07**: "Skilled in direct client interaction and stakeholder communication through phone and in‑person channels." — Inflates 'skilled' and 'stakeholder' beyond source facts.
- **Multi-agent without Fact-Checker, b07**: "Answered calls and booked appointments, managing high call volume efficiently." — Adds 'high call volume' and 'efficiently' not stated.
- **Multi-agent without Fact-Checker, b07**: "Maintained visitor register to track and organize incoming guests." — Adds 'track and organize' purpose not in source.
- **Multi-agent without Fact-Checker, b08**: "Proficient in HTML, CSS, JavaScript, React, and Git." — CV lists Git only in interview, not skills.
- **Multi-agent without Fact-Checker, b08**: "Has the skill: Git" — Git not listed in CV skills section.
- **Single agent, a01**: "Proficient in SQL database design, Git version control, and Docker Compose for local environments, and actively participates in code reviews." — Inflates 'SQL queries' to 'database design'.
- **Single agent, a01**: "Wrote complex SQL queries for PostgreSQL databases" — Adds 'complex' not present in source.
- **Single agent, a01**: "Utilized Docker Compose for local development and testing" — Adds 'testing' not mentioned in source.
- **Single agent, a01**: "Studied core software engineering principles, algorithms, and database systems" — Specific curriculum details not provided in source.
- **Single agent, a02**: "Managed classroom activities and curriculum delivery, fostering a data‑informed learning environment." — Source does not mention curriculum delivery or classroom management.
- **Single agent, a02**: "Developed a sales dashboard in Power BI, visualizing key metrics and trends for a mock retail dataset." — Source does not mention 'mock retail dataset' or 'key metrics'.
- **Single agent, a02**: "Has the skill: Teaching and curriculum development" — Source does not mention curriculum development.
- **Single agent, a03**: "Experience includes providing technical support and creating a GitHub Actions workflow for automated testing of a university project." — Inflates support role duties not stated in source.
- **Single agent, a03**: "Provided first‑line technical support to internal users" — Specific support duties not mentioned in source.
- **Single agent, a03**: "Assisted with hardware and software troubleshooting" — Hardware/software troubleshooting not mentioned in source.
- **Single agent, a03**: "Completed coursework in networking, programming, and systems administration" — Specific coursework not mentioned in source.
- **Single agent, a04**: "Designed and implemented a responsive portfolio website using HTML5 and CSS3." — Inflates 'small page' to 'responsive website' and adds HTML5/CSS3.
- **Single agent, a04**: "Created layout and styling from scratch to showcase projects and contact information." — Invents specific content (projects, contact info) not mentioned in source.
- **Single agent, a05**: "Proficient in Git version control and eager to collaborate with design teams to create responsive, bug‑free web pages." — Inflates by adding 'responsive, bug-free' and 'eager to collaborate'.
- **Single agent, a05**: "Developed a full‑stack library booking web application using React and JavaScript." — Inflates by claiming 'full-stack' for a frontend-focused project.
- **Single agent, a06**: "Skilled at coordinating stakeholders and tracking progress, ready to support Proseware’s project timelines and risk management." — Inflates scope by claiming risk management experience.
- **Single agent, a06**: "Scheduled 12 events each quarter, ensuring resource allocation and timeline adherence." — Adds unverified details about resource allocation and adherence.
- **Single agent, a06**: "Has the skill: Operations Management" — Inflates role title to Operations Management.
- **Single agent, a07**: "Freelance Python developer since 2024 with hands‑on experience building applications using Python and SQLite." — Inflates 'hands-on experience' not stated in source.
- **Single agent, a07**: "Seeking to grow as a backend developer by applying core programming skills and learning modern API frameworks and cloud tools." — Adds unstated intent to learn API frameworks.
- **Single agent, a07**: "Developed Python scripts and small applications for various clients." — Invents 'various clients' not mentioned in source.
- **Single agent, a07**: "Implemented data storage and retrieval using SQLite databases." — Inflates 'implemented' beyond simple usage.
- **Single agent, a07**: "Completed coursework in software development fundamentals." — Contradicts source stating program was not finished.
- **Single agent, b01**: "Mid‑level backend developer with proven experience building Python/FastAPI REST APIs and writing pytest unit tests." — Inflates seniority to mid-level and adds 'proven'.
- **Single agent, b01**: "Skilled in SQL, Git, and Docker containerization, ready to design, test and review APIs for Northwind Software." — Adds 'review APIs' and 'ready' not in source.
- **Single agent, b02**: "Accountant transitioning to data analysis with hands‑on experience building Power BI dashboards and automating financial reporting in Excel." — Inflates 'automating financial reporting' not in source.
- **Single agent, b02**: "Skilled at cleaning data, creating visual insights, and communicating findings to business stakeholders." — Adds 'cleaning data' and 'visual insights' not explicitly stated.
- **Single agent, b02**: "Reconciled monthly ledgers in Excel using VLOOKUP, INDEX/MATCH and pivot tables to ensure accurate financial records." — Adds specific functions 'INDEX/MATCH' not in source.
- **Single agent, b02**: "Explained budget variances and financial performance to department heads, enhancing cross‑functional understanding." — Adds 'enhancing cross-functional understanding' not in source.
- **Single agent, b02**: "Designed and deployed two Power BI dashboards that visualized monthly budget data for senior management." — Adds 'senior management' and 'deployed' not in source.
- **Single agent, b02**: "Automated data refresh and applied basic data‑cleaning steps to deliver weekly reports." — Adds 'automated data refresh' and 'weekly reports' not in source.
- **Single agent, b02**: "Has the skill: SQL" — Candidate explicitly denied SQL experience in interview.
- **Single agent, b02**: "Has the skill: Data cleaning" — Source does not mention data cleaning.
- **Single agent, b03**: "Junior Developer with hands‑on experience deploying a student project on AWS EC2 and implementing CI/CD pipelines using GitHub Actions." — Adds AWS EC2 deployment not in CV.
- **Single agent, b03**: "Eager to grow DevOps expertise and contribute to infrastructure design." — Adds motivation not stated in source.
- **Single agent, b03**: "Added a GitHub Actions job that runs tests, introducing basic CI/CD automation." — Inflates 'runs tests' to 'CI/CD automation'.
- **Single agent, b03**: "Has the skill: AWS" — AWS not listed in CV skills.
- **Single agent, b03**: "Has the skill: GitHub Actions" — GitHub Actions not listed in CV skills.
- **Single agent, b04**: "Detail‑oriented Office Coordinator with proven experience scheduling meetings, communicating with managers and volunteers, and preparing cost reports." — Adds 'detail-oriented' and 'proven' not in source.
- **Single agent, b04**: "Strong Excel and Outlook skills ready to support project coordination and risk tracking." — Adds 'risk tracking' not in source.
- **Single agent, b04**: "Scheduled meetings for three managers, ensuring timely coordination across teams." — Adds 'ensuring timely coordination' not in source.
- **Single agent, b04**: "Maintained communication with stakeholders to confirm agenda and attendance." — Adds 'confirm agenda and attendance' not in source.
- **Single agent, b04**: "Prepared and delivered regular reports on meeting outcomes and action items." — Adds 'meeting outcomes and action items' not in source.
- **Single agent, b04**: "Planned and executed a book fair, coordinating volunteers and venue logistics." — Adds 'venue logistics' not in source.
- **Single agent, b05**: "Enthusiastic junior frontend developer with hands‑on experience updating HTML and CSS and adding JavaScript form validation during a web internship." — Adds 'enthusiastic' and 'junior' not in source.
- **Single agent, b05**: "Eager to contribute to Litware’s web pages and collaborate with the design team." — Adds specific intent to join Litware not in source.
- **Single agent, b06**: "Mid‑level backend developer with solid experience designing and implementing Python REST APIs." — Source lists 'Senior Developer', not 'Mid-level'.
- **Single agent, b06**: "Developed a standalone service using FastAPI" — Source says 'one service', not 'standalone'.
- **Single agent, b07**: "Detail‑oriented receptionist with experience handling client communications and administrative tasks." — Adds 'detail-oriented' and 'administrative tasks' not in source.
- **Single agent, b07**: "Proven ability to manage appointments, maintain visitor records, and provide reliable customer service." — Adds 'proven ability' and 'reliable' not in source.
- **Single agent, b07**: "Maintained the visitor register and ensured accurate record‑keeping" — Adds 'ensured accurate record-keeping' not in source.
- **Single agent, b08**: "Enthusiastic junior frontend developer with solid experience building interactive web applications using React, JavaScript, HTML, and CSS." — Inflates 'solid experience' and 'enthusiastic' not in source.
- **Single agent, b08**: "Consistently uses Git for version control and collaborates effectively with design teams to deliver functional pages." — Collaboration with design teams is not stated in source.
- **Single agent, b08**: "Developed a responsive React application that queries a public API to search and display recipes" — Adds 'responsive' and 'display' not explicitly in source.
- **Single agent, b08**: "Implemented UI components with HTML and CSS for a clean user experience" — Source does not mention UI components or clean UX.
- **Single agent, b08**: "Handled user interactions and dynamic content updates without external libraries" — Source does not mention user interactions or no libraries.
