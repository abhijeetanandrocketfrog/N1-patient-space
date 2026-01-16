import psycopg2
import yaml


def load_db_config(path="config/config.yaml"):
    with open(path, "r") as f:
        config = yaml.safe_load(f)

    db = config.get("database", {})

    return {
        "host": db.get("host"),
        "dbname": db.get("database"),
        "user": db.get("user"),
        "password": db.get("password"),
        "port": db.get("port"),
    }


def fetch_eb_blocks(member_id, eb03_value):
    conn = None
    cursor = None

    try:
        conn = psycopg2.connect(**load_db_config())
        cursor = conn.cursor()

        query = """
            SELECT data
            FROM eb_blocks_v3
            WHERE member_id = %s
              AND data->>'EB03' = %s;
        """

        cursor.execute(query, (member_id, eb03_value))
        rows = cursor.fetchall()

        return [row[0] for row in rows]

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
