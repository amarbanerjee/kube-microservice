import os
import ssl
from pathlib import Path

from sqlalchemy import URL, make_url


def get_database_url() -> str:
    direct_url = os.getenv("DATABASE_URL")
    if direct_url:
        return direct_url

    secret_file = os.getenv("DATABASE_URL_FILE")
    if secret_file:
        value = Path(secret_file).read_text().strip()
        parsed = make_url(value)
        if parsed.drivername == "mysql+pymysql":
            query = {
                key: item
                for key, item in parsed.query.items()
                if key not in {"ssl_ca", "ssl_verify_cert", "ssl_verify_identity"}
            }
            return parsed.set(query=query).render_as_string(hide_password=False)
        return value

    return URL.create(
        drivername=os.getenv("DATABASE_DRIVER", "postgresql+psycopg"),
        username=os.environ["DATABASE_USER"],
        password=os.environ["DATABASE_PASSWORD"],
        host=os.getenv("DATABASE_HOST", "localhost"),
        port=int(os.getenv("DATABASE_PORT", "5432")),
        database=os.environ["DATABASE_NAME"],
    ).render_as_string(hide_password=False)


def get_database_connect_args(database_url: str) -> dict[str, object]:
    parsed_url = make_url(database_url)
    if parsed_url.drivername == "mysql+pymysql":
        context = ssl.create_default_context(cafile="/etc/ssl/certs/rds-global-bundle.pem")
        strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
        if strict_flag:
            context.verify_flags &= ~strict_flag
        return {"ssl": context}
    return {}
