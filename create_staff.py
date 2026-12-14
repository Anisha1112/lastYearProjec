
from getpass import getpass
from werkzeug.security import generate_password_hash
from database import get_connection, create_tables


def main():
    create_tables()

    name = input("Enter staff name: ").strip()
    username = input("Create staff username: ").strip()

    if not name or not username:
        print("Name and username are required.")
        return

    password = getpass("Create password (minimum 12 characters): ")

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    confirm_password = getpass("Confirm password: ")

    if password != confirm_password:
        print("Passwords do not match.")
        return

    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO staff (name, username, password_hash)
            VALUES (?, ?, ?)
            """,
            (
                name,
                username,
                generate_password_hash(password),
            ),
        )

        connection.commit()
        print("Staff account created successfully!")

    except Exception as error:
        connection.rollback()

        if "UNIQUE constraint failed" in str(error):
            print("This username already exists.")
        else:
            print("Could not create staff account:", error)

    finally:
        connection.close()


if __name__ == "__main__":
    main()
