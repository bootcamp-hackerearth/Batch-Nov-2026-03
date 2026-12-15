
from sqlalchemy import text
from coding.api import create_app
from coding.api.extensions import db

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        db.session.execute(text("SELECT 1"))
        print("MySQL connection successful!")

    app.run(debug=True)
