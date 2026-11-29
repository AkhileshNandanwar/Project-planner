import sqlite3
from pathlib import Path
from contextlib import contextmanager


# Database location
DB_PATH = Path(__file__).resolve().parent / "data" / "planner.db"


# Fictional team and entity mapping
TEAM_MAPPING = {

    "Vikram Sharma": {

        "Finance,Retail":
            "Rahul Mehta,Aditya Joshi,Varun Shah,Sameer Khan",

        "Infrastructure,Operations,IT Services,Technology":
            "Rohit Verma,Kunal Desai,Aman Gupta,Vivek Rao,Nikhil Jain,Manish Patel",

        "Digital Banking,Payments":
            "Yash Kapoor,Harsh Malhotra"
    },

    "Neha Kapoor": {

        "Insurance,Consumer Banking,Corporate Banking":
            "Rajat Singh,Ankit Sinha,Kartik Bose,Pranav Kulkarni,Arnav Das,Farhan Ali,Dev Mishra",

        "International Services":
            "Rishabh Saxena,Sahil Bhatia",

        "Leasing,Investment,Asset Management":
            "Priya Nair,Sneha Iyer",

        "Mobile Security":
            "Dhruv Agarwal,Parth Thakur,Om Chavan",

        "Application Security":
            "Saurabh Mishra,Ananya Sen,Ayush Pandey,Kavya Reddy"
    }
}


# Database connection
@contextmanager
def db(write=False):

    DB_PATH.parent.mkdir(exist_ok=True)

    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row

    c.execute("PRAGMA foreign_keys=ON")

    try:
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        c.commit()

    except BaseException:
        c.rollback()
        raise

    finally:
        c.close()


# Initialize database tables
def init_db():

    with db(True) as c:

        for sql in [

            """
            CREATE TABLE IF NOT EXISTS resources (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                manager TEXT NOT NULL,
                UNIQUE(name, manager)
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS entities (
                name TEXT PRIMARY KEY,
                manager TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS eligibility (
                entity TEXT REFERENCES entities(name),
                resource_id INTEGER REFERENCES resources(id),
                PRIMARY KEY(entity, resource_id)
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY,
                entity TEXT NOT NULL,
                resource_id INTEGER NOT NULL,
                application_id TEXT NOT NULL,
                application_name TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                booked_by TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Confirmed',
                CHECK(start_date <= end_date),
                FOREIGN KEY(entity, resource_id)
                    REFERENCES eligibility(entity, resource_id)
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS leaves (
                id INTEGER PRIMARY KEY,
                resource_id INTEGER REFERENCES resources(id),
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                reason TEXT NOT NULL,
                CHECK(start_date <= end_date)
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS holidays (
                holiday_date TEXT PRIMARY KEY,
                holiday_name TEXT NOT NULL
            )
            """

        ]:
            c.execute(sql)

        # Populate fictional resources and entities
        for manager, groups in TEAM_MAPPING.items():

            for entities, members in groups.items():

                for name in members.split(","):

                    c.execute(
                        """
                        INSERT OR IGNORE INTO resources(name, manager)
                        VALUES (?, ?)
                        """,
                        (name, manager)
                    )

                    rid = c.execute(
                        """
                        SELECT id FROM resources
                        WHERE name = ? AND manager = ?
                        """,
                        (name, manager)
                    ).fetchone()[0]

                    for entity in entities.split(","):

                        c.execute(
                            """
                            INSERT OR IGNORE INTO entities
                            VALUES (?, ?)
                            """,
                            (entity, manager)
                        )

                        c.execute(
                            """
                            INSERT OR IGNORE INTO eligibility
                            VALUES (?, ?)
                            """,
                            (entity, rid)
                        )


# Convert database results into dictionaries
def rows(c, sql, args=()):

    return [
        dict(r)
        for r in c.execute(sql, args)
    ]


# Fetch all entities
def entities():

    with db() as c:

        return rows(
            c,
            "SELECT * FROM entities ORDER BY name"
        )


# Fetch resources based on entity and manager
def resources(entity=None, manager=None):

    with db() as c:

        return rows(
            c,
            """
            SELECT r.*
            FROM resources r

            WHERE (? IS NULL OR r.manager = ?)

            AND (
                ? IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM eligibility e
                    WHERE e.resource_id = r.id
                    AND e.entity = ?
                )
            )

            ORDER BY r.name
            """,
            (manager, manager, entity, entity)
        )


# Initialize database when executed directly
if __name__ == "__main__":

    init_db()

    print(
        f"Database ready: "
        f"{len(entities())} entities, "
        f"{len(resources())} resources"
    )