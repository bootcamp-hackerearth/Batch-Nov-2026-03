from uuid import uuid4

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from alembic.migration import MigrationContext
from flask_migrate import upgrade, downgrade

from config import DATABASE_URL
from coding import create_app
from coding.extensions import db


url = make_url(DATABASE_URL)

assert url.get_backend_name() == "mysql"

database_name = "migration_test_" + uuid4().hex

admin_engine = create_engine(url.set(database=None))

created = False

expected_head = "ef7e4dd5cacb"


def current_revision():

    with db.engine.connect() as connection:

        return MigrationContext.configure(
            connection
        ).get_current_revision()


try:

    with admin_engine.begin() as connection:

        connection.execute(text(
            f"CREATE DATABASE `{database_name}`"
        ))

    created = True

    print("SUCCESS: Temporary migration database created")

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI":
            url.set(database=database_name)
    })

    with app.app_context():

        try:

            assert db.engine.url.database == database_name

            expected_tables = set(db.metadata.tables.keys())

            print("\nSTEP 1: Upgrade from base to head")

            upgrade(
                directory="migrations",
                revision="head"
            )

            assert current_revision() == expected_head

            tables = set(
                inspect(db.engine).get_table_names()
            )

            assert expected_tables.issubset(tables)

            print("PASS: Initial migration upgrade")
            print("Revision:", current_revision())
            print("Application tables:", len(expected_tables))

            print("\nSTEP 2: Downgrade from head to base")

            downgrade(
                directory="migrations",
                revision="base"
            )

            assert current_revision() is None

            remaining = set(
                inspect(db.engine).get_table_names()
            ) - {"alembic_version"}

            assert not remaining, remaining

            print("PASS: Full migration downgrade")
            print("Remaining application tables:", len(remaining))

            print("\nSTEP 3: Re-upgrade from base to head")

            upgrade(
                directory="migrations",
                revision="head"
            )

            assert current_revision() == expected_head

            restored = set(
                inspect(db.engine).get_table_names()
            )

            assert expected_tables.issubset(restored)

            print("PASS: Migration re-upgrade")
            print("Restored application tables:", len(expected_tables))

            print("\nSUCCESS: Migration verification completed")

        finally:

            db.session.remove()
            db.engine.dispose()

finally:

    try:

        if created:

            with admin_engine.begin() as connection:

                connection.execute(text(
                    f"DROP DATABASE `{database_name}`"
                ))

            print("SUCCESS: Temporary migration database removed")

    finally:
        admin_engine.dispose()
