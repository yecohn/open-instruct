"""
Tenbis API client for programmatic credit loading.

Usage:
    # Interactive mode (will prompt for OTP code sent to your email):
    python scripts/tenbis/tenbis_client.py --email your@email.com --amount 100

    # Check balance only:
    python scripts/tenbis/tenbis_client.py --email your@email.com --balance

    # Use environment variables:
    export TENBIS_EMAIL=your@email.com
    python scripts/tenbis/tenbis_client.py --amount 100

Authentication:
    Tenbis uses OTP (one-time password) via email. When you run this script,
    it will send a verification code to your email. Enter the code when prompted.
    Sessions are cached locally so you don't need to re-authenticate every time.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

try:
    import cloudscraper
except ImportError:
    print("Missing dependency: cloudscraper")
    print("Install it with: pip install cloudscraper")
    sys.exit(1)


SESSION_CACHE_DIR = Path.home() / ".tenbis"
SESSION_CACHE_FILE = SESSION_CACHE_DIR / "session.json"

BASE_URL = "https://www.10bis.co.il/NextApi"
API_URL = "https://api.10bis.co.il/api/v1"

DEFAULT_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,he-IL;q=0.8,he;q=0.7",
    "X-App-Type": "web",
    "Language": "en",
    "Origin": "https://www.10bis.co.il",
}


class TenbisClient:
    """Client for interacting with the Tenbis API."""

    def __init__(self):
        self.scraper = cloudscraper.create_scraper()
        self.scraper.headers.update(DEFAULT_HEADERS)
        self.session_token = None
        self.shopping_cart_guid = None

    # ------------------------------------------------------------------ #
    #  Authentication
    # ------------------------------------------------------------------ #

    def request_otp(self, email: str) -> dict:
        """Send OTP code to the user's email. Returns auth metadata."""
        url = f"{BASE_URL}/GetUserAuthenticationDataAndSendAuthenticationCodeToUser"
        payload = {"culture": "he-IL", "uiCulture": "he", "email": email}
        resp = self.scraper.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("Success"):
            errors = data.get("Errors", [])
            msg = errors[0].get("ErrorDesc", "Unknown error") if errors else "Unknown error"
            raise RuntimeError(f"Failed to request OTP: {msg}")

        self.shopping_cart_guid = data["Data"].get("ShoppingCartGuid", data.get("ShoppingCartGuid"))
        return data["Data"]

    def verify_otp(self, email: str, auth_token: str, otp_code: str) -> str:
        """Verify the OTP code and obtain a session token."""
        url = f"{BASE_URL}/GetUserV2"
        payload = {
            "shoppingCartGuid": self.shopping_cart_guid,
            "culture": "he-IL",
            "uiCulture": "he",
            "email": email,
            "authenticationToken": auth_token,
            "authenticationCode": otp_code,
        }
        resp = self.scraper.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("Success"):
            errors = data.get("Errors", [])
            msg = errors[0].get("ErrorDesc", "Unknown error") if errors else "Unknown error"
            raise RuntimeError(f"OTP verification failed: {msg}")

        self.shopping_cart_guid = data.get("ShoppingCartGuid", self.shopping_cart_guid)
        return data

    def login(self, email: str) -> None:
        """Full interactive login flow: request OTP, prompt user, verify."""
        # Try cached session first
        if self._load_session(email):
            print("Restored cached session. Verifying...")
            try:
                self.get_user_report()
                print("Session is still valid.")
                return
            except Exception:
                print("Cached session expired. Re-authenticating...")

        print(f"Requesting OTP code for {email}...")
        auth_data = self.request_otp(email)
        auth_token = auth_data.get("codeAuthenticationData", {}).get("authenticationToken", "")

        if not auth_token:
            raise RuntimeError(
                "Could not obtain authentication token. Check that your email is registered with Tenbis."
            )

        print("A verification code has been sent to your email.")
        otp_code = input("Enter the OTP code: ").strip()

        self.verify_otp(email, auth_token, otp_code)
        self._save_session(email)
        print("Login successful!")

    # ------------------------------------------------------------------ #
    #  Session caching
    # ------------------------------------------------------------------ #

    def _save_session(self, email: str) -> None:
        SESSION_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache = {
            "email": email,
            "cookies": dict(self.scraper.cookies),
            "shopping_cart_guid": self.shopping_cart_guid,
            "timestamp": time.time(),
        }
        SESSION_CACHE_FILE.write_text(json.dumps(cache, indent=2))
        SESSION_CACHE_FILE.chmod(0o600)

    def _load_session(self, email: str) -> bool:
        if not SESSION_CACHE_FILE.exists():
            return False
        try:
            cache = json.loads(SESSION_CACHE_FILE.read_text())
            if cache.get("email") != email:
                return False
            # Sessions older than 12 hours are likely expired
            if time.time() - cache.get("timestamp", 0) > 12 * 3600:
                return False
            for name, value in cache.get("cookies", {}).items():
                self.scraper.cookies.set(name, value)
            self.shopping_cart_guid = cache.get("shopping_cart_guid")
            return True
        except (json.JSONDecodeError, KeyError):
            return False

    # ------------------------------------------------------------------ #
    #  Account info
    # ------------------------------------------------------------------ #

    def get_user_report(self) -> dict:
        """Get user transactions report including card info and balance."""
        url = f"{BASE_URL}/UserTransactionsReport"
        payload = {"culture": "he-IL", "uiCulture": "he", "dateBias": "0"}
        resp = self.scraper.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("Success"):
            errors = data.get("Errors", [])
            msg = errors[0].get("ErrorDesc", "Unknown error") if errors else "Unknown error"
            raise RuntimeError(f"Failed to get user report: {msg}")

        return data["Data"]

    def get_balance_info(self) -> dict:
        """Get a summary of balance and available credit."""
        report = self.get_user_report()

        result = {"moneycards": [], "credit_conversion": None}

        # Extract moneycard info
        moneycards = report.get("moneycards", report.get("Moneycards", []))
        for card in moneycards:
            card_info = {
                "id": card.get("moneycardId", card.get("MoneycardId")),
                "type": card.get("moneycardType", card.get("MoneycardType")),
                "balance": card.get("balance", card.get("Balance")),
                "monthly_budget": card.get("monthlyBudget", card.get("MonthlyBudget")),
                "used": card.get("used", card.get("Used")),
            }
            result["moneycards"].append(card_info)

        # Extract credit conversion info
        credit_conv = report.get("tenbisCreditConversion", report.get("TenbisCreditConversion"))
        if credit_conv:
            result["credit_conversion"] = {
                "enabled": credit_conv.get("isEnabled", credit_conv.get("IsEnabled")),
                "available_amount": credit_conv.get("availableAmount", credit_conv.get("AvailableAmount")),
            }

        return result

    # ------------------------------------------------------------------ #
    #  Credit loading
    # ------------------------------------------------------------------ #

    def load_credit(self, amount: float, moneycard_id: int | None = None) -> dict:
        """
        Load credit onto the Tenbis card.

        Args:
            amount: Amount in NIS to load.
            moneycard_id: The card ID to charge. If None, uses the first
                          available card from the account.

        Returns:
            API response data.
        """
        if moneycard_id is None:
            balance_info = self.get_balance_info()
            if not balance_info["moneycards"]:
                raise RuntimeError("No moneycards found on your account.")
            moneycard_id = balance_info["moneycards"][0]["id"]
            print(f"Using moneycard ID: {moneycard_id}")

            # Check available amount
            credit_conv = balance_info.get("credit_conversion")
            if credit_conv:
                available = credit_conv.get("available_amount", 0)
                if available is not None and amount > available:
                    raise ValueError(f"Requested amount ({amount} NIS) exceeds available credit ({available} NIS).")

        url = f"{API_URL}/Payments/LoadTenbisCredit"
        payload = {"amount": amount, "moneycardIdToCharge": moneycard_id}

        resp = self.scraper.patch(url, json=payload)
        resp.raise_for_status()

        print(f"Successfully loaded {amount} NIS to your Tenbis card!")
        return resp.json() if resp.text else {"status": "ok"}


# ---------------------------------------------------------------------- #
#  CLI
# ---------------------------------------------------------------------- #


def main():
    parser = argparse.ArgumentParser(description="Tenbis API client - load credit programmatically")
    parser.add_argument(
        "--email", default=os.environ.get("TENBIS_EMAIL"), help="Tenbis account email (or set TENBIS_EMAIL env var)"
    )
    parser.add_argument("--amount", type=float, help="Amount in NIS to load as credit")
    parser.add_argument("--balance", action="store_true", help="Show balance info only (no credit loading)")
    parser.add_argument(
        "--card-id", type=int, default=None, help="Specific moneycard ID to charge (auto-detected if omitted)"
    )
    args = parser.parse_args()

    if not args.email:
        parser.error("Email is required. Use --email or set TENBIS_EMAIL env var.")

    if not args.balance and args.amount is None:
        parser.error("Specify --amount <NIS> to load credit, or --balance to check balance.")

    client = TenbisClient()
    client.login(args.email)

    if args.balance:
        info = client.get_balance_info()
        print("\n--- Balance Info ---")
        for card in info["moneycards"]:
            print(f"  Card ID: {card['id']}")
            print(f"    Type:           {card['type']}")
            print(f"    Balance:        {card['balance']} NIS")
            print(f"    Monthly Budget: {card['monthly_budget']} NIS")
            print(f"    Used:           {card['used']} NIS")
        if info["credit_conversion"]:
            cc = info["credit_conversion"]
            print("\n  Credit Conversion:")
            print(f"    Enabled:   {cc['enabled']}")
            print(f"    Available: {cc['available_amount']} NIS")
        return

    if args.amount is not None:
        if args.amount <= 0:
            parser.error("Amount must be positive.")
        client.load_credit(args.amount, moneycard_id=args.card_id)


if __name__ == "__main__":
    main()
