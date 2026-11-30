import sqlite3
from pathlib import Path
from contextlib import contextmanager


# ==========================================
# DATABASE PATH
# ==========================================

DB_PATH = (
    Path(__file__).resolve().parent
    / 'data'
    / 'planner.db'
)


# ==========================================
# TEAM AND ENTITY MAPPING (DEMO DATA)
# ==========================================

TEAM_MAPPING = {

    'Aditya Mehra': {

        'NovaBank,Vertex Finance':
            'Aarav Sharma,Vihaan Kapoor,Kabir Malhotra,Zayan Khan',

        'CoreLink,TechSphere,Innova Systems,CloudBridge':
            'Vivaan Joshi,Ishaan Verma,Dhruv Saxena,'
            'Neil Bhatia,Arnav Sethi,Reyansh Rao',

        'SilverPay,Finora':
            'Devansh Patel,Ayaan Desai'
    },

    'Ananya Khanna': {

        'EuroVista,PrimeCredit,BlueStone Capital':
            'Rudra Nair,Advait Shah,Samar Gill,'
            'Atharv Kulkarni,Krish Menon,'
            'Zaid Mirza,Veer Chawla',

        'Horizon Assurance':
            'Yash Agarwal,Rishi Sinha',

        'AutoNova,EverTrust,CapitalLease':
            'Myra Iyer,Varun Reddy',

        'Digital Mobility':
            'Shaurya Das,Laksh Mehta,Parth Bansal',

        'CyberShield':
            'Nikhil Bose,Kiara Sen,'
            'Aryan Mathur,Tara Pillai'
    }
}


# ==========================================
# DATABASE CONNECTION
# ==========================================

@contextmanager
def db(write=False):

    DB_PATH.parent.mkdir(exist_ok=True)

    c = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    c.row_factory = sqlite3.Row

    c.execute('PRAGMA foreign_keys=ON')

    try:

        c.execute(
            'BEGIN IMMEDIATE'
            if write
            else 'BEGIN'
        )

        yield c

        c.commit()

    except BaseException:

        c.rollback()
        raise

    finally:

        c.close()


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def init_db():

    with db(True) as c:

        for sql in [

            # Resources table

            '''
            CREATE TABLE IF NOT EXISTS resources(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                manager TEXT NOT NULL,
                UNIQUE(name, manager)
            )
            ''',

            # Entities table

            '''
            CREATE TABLE IF NOT EXISTS entities(
                name TEXT PRIMARY KEY,
                manager TEXT NOT NULL
            )
            ''',

            # Eligibility mapping table

            '''
            CREATE TABLE IF NOT EXISTS eligibility(
                entity TEXT REFERENCES entities(name),
                resource_id INTEGER REFERENCES resources(id),
                PRIMARY KEY(entity, resource_id)
            )
            ''',

            # Bookings table

            '''
            CREATE TABLE IF NOT EXISTS bookings(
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
            ''',

            # Leaves table

            '''
            CREATE TABLE IF NOT EXISTS leaves(
                id INTEGER PRIMARY KEY,
                resource_id INTEGER REFERENCES resources(id),
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                reason TEXT NOT NULL,

                CHECK(start_date <= end_date)
            )
            ''',

            # Holidays table

            '''
            CREATE TABLE IF NOT EXISTS holidays(
                holiday_date TEXT PRIMARY KEY,
                holiday_name TEXT NOT NULL
            )
            '''

        ]:

            c.execute(sql)


        # ==================================
        # APPLICATION SETTINGS
        # ==================================

        c.execute(
            '''
            CREATE TABLE IF NOT EXISTS settings(
                key TEXT PRIMARY KEY,
                value TEXT
            )
            '''
        )


        # ==================================
        # INITIAL TEAM DATA SEEDING
        # ==================================

        seed = not c.execute(
            "SELECT 1 FROM settings WHERE key='seeded'"
        ).fetchone()

        for manager, groups in (
            TEAM_MAPPING.items() if seed else []
        ):

            for entity_names, members in groups.items():

                for name in members.split(','):

                    c.execute(
                        '''
                        INSERT OR IGNORE INTO resources(
                            name,
                            manager
                        )
                        VALUES (?, ?)
                        ''',
                        (name, manager)
                    )

                    rid = c.execute(
                        '''
                        SELECT id
                        FROM resources
                        WHERE name=? AND manager=?
                        ''',
                        (name, manager)
                    ).fetchone()[0]

                    for entity in entity_names.split(','):

                        c.execute(
                            '''
                            INSERT OR IGNORE INTO entities
                            VALUES (?, ?)
                            ''',
                            (entity, manager)
                        )

                        c.execute(
                            '''
                            INSERT OR IGNORE INTO eligibility
                            VALUES (?, ?)
                            ''',
                            (entity, rid)
                        )

        c.execute(
            '''
            INSERT OR IGNORE INTO settings
            VALUES ('seeded', '1')
            '''
        )


        # ==================================
        # ROADMAP SYNCHRONIZATION STATE
        # ==================================

        c.execute(
            '''
            CREATE TABLE IF NOT EXISTS sync_state(
                id INTEGER PRIMARY KEY CHECK(id=1),
                revision INTEGER DEFAULT 0,
                exported INTEGER DEFAULT -1,
                error TEXT,
                updated TEXT
            )
            '''
        )

        c.execute(
            '''
            INSERT OR IGNORE INTO sync_state(id)
            VALUES (1)
            '''
        )


        # ==================================
        # AUTOMATIC BOOKING SYNC TRIGGERS
        # ==================================

        for event in (
            'INSERT',
            'UPDATE',
            'DELETE'
        ):

            c.execute(
                f'''
                CREATE TRIGGER IF NOT EXISTS
                    booking_sync_{event}

                AFTER {event} ON bookings

                BEGIN

                    UPDATE sync_state
                    SET revision = revision + 1
                    WHERE id = 1;

                END
                '''
            )


        # ==================================
        # AUTHENTICATION AND USER MANAGEMENT
        # ==================================

        c.execute(
            '''
            CREATE TABLE IF NOT EXISTS users(

                id INTEGER PRIMARY KEY,

                username TEXT NOT NULL
                    UNIQUE COLLATE NOCASE,

                full_name TEXT NOT NULL,

                email TEXT,

                password_hash TEXT NOT NULL,

                role TEXT NOT NULL CHECK(
                    role IN (
                        'ENTITY_SPOC',
                        'INTERNAL_VIEWER',
                        'INTERNAL_MANAGER',
                        'SYSTEM_ADMIN'
                    )
                ),

                active INTEGER NOT NULL DEFAULT 1,

                must_change_password
                    INTEGER NOT NULL DEFAULT 0,

                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )


        # Disable mandatory first-login password change

        c.execute(
            '''
            UPDATE users
            SET must_change_password=0
            WHERE must_change_password!=0
            '''
        )


        # ==================================
        # ENTITY-SPECIFIC ACCESS CONTROL
        # ==================================

        c.execute(
            '''
            CREATE TABLE IF NOT EXISTS user_entities(

                user_id INTEGER NOT NULL
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                entity TEXT NOT NULL
                    REFERENCES entities(name)
                    ON DELETE CASCADE,

                PRIMARY KEY(user_id, entity)
            )
            '''
        )


        # ==================================
        # AUDIT LOG
        # ==================================

        c.execute(
            '''
            CREATE TABLE IF NOT EXISTS audit_log(

                id INTEGER PRIMARY KEY,

                username TEXT,

                action TEXT NOT NULL,

                details TEXT,

                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )


# ==========================================
# DATABASE QUERY HELPER
# ==========================================

def rows(c, sql, args=()):

    return [
        dict(r)
        for r in c.execute(sql, args)
    ]


# ==========================================
# FETCH ALL ENTITIES
# ==========================================

def entities():

    with db() as c:

        return rows(
            c,
            '''
            SELECT *
            FROM entities
            ORDER BY name
            '''
        )


# ==========================================
# FETCH RESOURCES
# ==========================================

def resources(entity=None, manager=None):

    with db() as c:

        return rows(
            c,
            '''
            SELECT r.*

            FROM resources r

            WHERE
                (? IS NULL OR r.manager=?)

                AND

                (
                    ? IS NULL

                    OR EXISTS(
                        SELECT 1
                        FROM eligibility e

                        WHERE e.resource_id=r.id
                        AND e.entity=?
                    )
                )

            ORDER BY r.name
            ''',
            (
                manager,
                manager,
                entity,
                entity
            )
        )


# ==========================================
# DIRECT DATABASE INITIALIZATION
# ==========================================

if __name__ == '__main__':

    init_db()

    print(
        f'Database ready: '
        f'{len(entities())} entities, '
        f'{len(resources())} resources'
    )