"""Check the Supabase REST gateway without a key. Request zero rows."""
import argparse
import re

import httpx

TABLES = ("actors", "dispatch_jobs", "offers", "orders", "payment_events",
          "order_events", "rider_locations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-ref", required=True)
    ref = parser.parse_args().project_ref
    if not re.fullmatch("[a-z0-9]{20}", ref):
        parser.error("Expected a Supabase project reference")
    ok = True
    with httpx.Client(base_url=f"https://{ref}.supabase.co/rest/v1/", timeout=20) as client:
        for table in TABLES:
            try:
                response = client.get(table, params={"select": "*", "limit": 0})
                print(table, response.status_code)
                ok &= response.status_code == 401
            except httpx.HTTPError as error:
                print(table, type(error).__name__)
                ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
