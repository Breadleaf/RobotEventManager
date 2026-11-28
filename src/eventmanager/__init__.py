import io
import random as rng
import socket
from dataclasses import dataclass, field

import qrcode

PORT: int = 8123


@dataclass
class Person:
    name: str


@dataclass
class Match:
    combatantA: Person
    combatantB: Person
    winner: Person | None = None


@dataclass
class Round:
    matches: list[Match] = field(default_factory=list)


@dataclass
class Event:
    participants: list[Person] = field(default_factory=list)
    rounds: list[Round] = field(default_factory=list)
    current_round_idx: int = 0
    current_match_idx: int = 0
    champion: Person | None = None


from flask import Flask, redirect, request, send_file

app: Flask = Flask(__name__)
event: Event = Event()


CSS = """
<meta name='viewport' content='width=device-width, initial-scale=1.0'>
<style>
</style>
"""

@app.route("/")
def index():
    return redirect("/api/match")


def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@app.route("/api/qr")
def qr_code():
    url = f"http://{get_local_ip()}:{PORT}/api/register"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/api/register", methods=["GET"])
def register():
    return f"""
    <!DOCTYPE html>
    <html>
    <head><title>Register</title></head>
    {CSS}
    <body>
        <h2>Register</h2>
        <form action='/api/submit' method='POST'>
            <label for='name'>Your Name</label><br/>
            <input type='text' id='name' name='name' required autocomplete='off'><br/>
            <button type='submit'>Submit Registration</button>
        </form>
    </body>
    </html>
    """


@app.route("/api/submit", methods=["POST"])
def submit():
    name = request.form.get("name")
    if not name:
        return "All fields are required!", 400
    event.participants.append(Person(name))
    return f"""
    <!DOCTYPE hmtl>
    <html>
    <head><title>Success</title></head>
    {CSS}
    <body>
        <h2 style='color: green;'>Thank You!</h2>
        <p><b>{name}</b> has been registered successfully.</p>
        <p>You can close this window now.</p>
    </body>
    </html>
    """


@app.route("/api/randomize")
def randomize():
    event.current_round_idx = 0
    event.current_match_idx = 0
    event.champion = None

    shuffled = event.participants[:]
    rng.shuffle(shuffled)

    first_round_matches = []
    for i in range(0, len(shuffled) - 1, 2):
        first_round_matches.append(
            Match(combatantA=shuffled[i], combatantB=shuffled[i + 1])
        )

    event.rounds = [Round(matches=first_round_matches)]
    return redirect("/api/match")


@app.route("/api/force")
def force_match():
    if not event.rounds:
        return "No active tournament rounds found!", 400

    a_name = request.args.get("a")
    b_name = request.args.get("b")

    if not a_name or not b_name:
        return (
            "Please provide both 'a' and 'b' query parameters (e.g., /api/force?a=Mom&b=Dad)",
            400,
        )

    current_round = event.rounds[event.current_round_idx]

    unplayed_matches = current_round.matches[event.current_match_idx :]
    available_persons = []
    for m in unplayed_matches:
        available_persons.append(m.combatantA)
        available_persons.append(m.combatantB)

    person_a = next(
        (p for p in available_persons if p.name.lower() == a_name.lower()), None
    )
    person_b = next(
        (p for p in available_persons if p.name.lower() == b_name.lower()), None
    )

    if not person_a or not person_b:
        return (
            f"Error: both '{a_name}' and '{b_name}' must be unplayed participants in the current round rool!",
            400,
        )

    if person_a == person_b:
        return "Error: Cannot pair a person against themselves!", 400

    remaining_persons = [
        p for p in available_persons if p != person_a and p != person_b
    ]

    new_unplayed_matches = [Match(combatantA=person_a, combatantB=person_b)]
    for i in range(0, len(remaining_persons) - 1, 2):
        new_unplayed_matches.append(
            Match(combatantA=remaining_persons[i], combatantB=remaining_persons[i + 1])
        )

    completed_matches = current_round.matches[: event.current_match_idx]
    current_round.matches = completed_matches + new_unplayed_matches

    return redirect("/api/match")


@app.route("/api/match", methods=["GET", "POST"])
def match():
    if not event.rounds:
        return f"""
        <!DOCTYPE html>
        <html>
        {CSS}
        <body>
            <h2>No Active Tournament</h2>
            <p>Please register participants first, then visit <b>/api/randomize</b>.</p>
        </body>
        </html>
        """

    current_round = event.rounds[event.current_round_idx]

    if request.method == "POST" and not event.champion:
        winner = request.form.get("winner")
        current_match = current_round.matches[event.current_match_idx]

        if winner == "1":
            current_match.winner = current_match.combatantA
        elif winner == "2":
            current_match.winner = current_match.combatantB

        event.current_match_idx += 1

        if event.current_match_idx >= len(current_round.matches):
            round_winners = [m.winner for m in current_round.matches if m.winner]

            if len(round_winners) == 1:
                event.champion = round_winners[0]
            else:
                next_round_matches = []
                for i in range(0, len(round_winners) - 1, 2):
                    next_round_matches.append(
                        Match(
                            combatantA=round_winners[i], combatantB=round_winners[i + 1]
                        )
                    )
                event.rounds.append(Round(matches=next_round_matches))
                event.current_round_idx += 1
                event.current_match_idx = 0

        return redirect("/api/match")

    html = f"""
    <!DOCTYPE html>
    <html>
    <head><title>Tournament Dashboard</title></head>
    {CSS}
    <body>
        <h2>Tournament Dashboard</h2>
        <p><a href='/api/qr' target='_blank'>View QR Code for Registration</a></p>
        <hr/>
    """

    for r_idx, r in enumerate(event.rounds):
        html += f"<h3>Round {r_idx + 1}</h3><ul>"
        for m_idx, m in enumerate(r.matches):
            if m.winner:
                status = f"<span style='color: green; font-weight: bold;'>Winner: {m.winner.name}</span>"
            elif (
                not event.champion
                and r_idx == event.current_round_idx
                and m_idx == event.current_match_idx
            ):
                status = (
                    "<span style='color: orange; font-weight: bold;'>IN PROGRESS</span>"
                )
            else:
                status = "<span style='color: gray;'>Unplayed</span>"
            html += f"<li><b>{m.combatantA.name}</b> vs <b>{m.combatantB.name}</b> - {status}</li>"
        html += "</ul>"

    html += "<hr/>"

    if event.champion:
        html += f"""
        <div>
            <h2>CHAMPION</h2>
            <p>{event.champion.name}</p>
        </div>
        """
    else:
        curr_match = current_round.matches[event.current_match_idx]
        html += f"""
        <div>
            <h2>Current Match (Round {event.current_round_idx + 1})</h2>
            <p>
                {curr_match.combatantA.name} <span style='color: red;'>VS</span> {curr_match.combatantB.name}
            </p>
            <form method='POST'>
                <button type='submit' name='winner' value='1'>Winner is: {curr_match.combatantA.name}</button>
                <button type='submit' name='winner' value='2'>Winner is: {curr_match.combatantB.name}</button>
            </form>
        </div>
        """

    html += """
    </body>
    </html>
    """

    return html


def main() -> None:
    app.run(host="0.0.0.0", port=PORT, debug=True)


if __name__ == "__main__":
    main()
