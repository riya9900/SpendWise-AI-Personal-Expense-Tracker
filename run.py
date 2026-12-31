"""Start SpendWise AI on your own computer:  python run.py"""
import socket
import sys

from app import create_app

PORT = 5000
app = create_app()


def port_is_taken(port):
    """True if something already answers on this port.

    Windows can let a second copy start on a busy port. The old copy may then
    keep answering, so you would see the app as it was before your last change.
    """
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    if port_is_taken(PORT):
        sys.exit(f"Port {PORT} is already in use, probably by an older SpendWise AI "
                 "window. Stop it (Ctrl+C in that window) and run this again.")
    # 127.0.0.1 means only this computer can open the app.
    app.run(host="127.0.0.1", port=PORT)
