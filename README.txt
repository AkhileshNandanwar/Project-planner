Security Project Planner V2 (fresh local prototype)
Windows / Python 3.11 or 3.12 recommended.
Open extracted project_planner_v2 folder in VS Code. In PowerShell:
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe database.py
.\venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
Open http://localhost:8501. Stop with Ctrl+C.
Fresh database automatically created in data/planner.db. Do not replace with V1 database.
Verify TEAM_MAPPING in database.py before entering real records. Import bookings using template, one allocation per row. Leaves and holidays entered manually. No authentication, SharePoint sync or deployment. Names entered are not authenticated. No detailed change history. Back up database while app is stopped. Existing overlapping projects allowed; leave blocks allocation; later leave can create a visible conflict. Alternative search is 90 days. Calendar filters are not access controls. Export raw record sheets contain all records.
