import argparse

from coding import create_app
from coding.extensions import db
from coding.models.suggestion import QueryModel


def main():

    parser = argparse.ArgumentParser(
        description="Find a clinical query associated with a suggestion."
    )

    parser.add_argument("--enc-id", required=True)
    parser.add_argument("--suggestion-id", required=True)

    args = parser.parse_args()

    app = create_app()

    with app.app_context():

        statement = db.select(QueryModel).where(
            QueryModel.enc_id == args.enc_id,
            QueryModel.sugg_id == args.suggestion_id
        )

        queries = db.session.execute(
            statement
        ).scalars().all()

        if len(queries) != 1:
            raise SystemExit(
                f"Expected one linked query; found {len(queries)}"
            )

        query = queries[0]

        print("Automatic query ID:", query.query_id)
        print("Query status:", query.status)


if __name__ == "__main__":
    main()
