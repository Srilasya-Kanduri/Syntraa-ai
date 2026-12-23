"""ILLUSTRATIVE DEMO DATA for the four workspaces. All people and records are fictional.

The data contains deliberate problems (double bookings, incomplete teams, duplicates,
over-capacity allocations) so the agents have something real to find.

    python -m syntra.db.seed            # load if the database is empty
    python -m syntra.db.seed --reset    # wipe everything (including history) and reload
"""
from __future__ import annotations

import sys

from ..config import load_settings
from .database import Database, dumps, now_iso

FIRST = ["Aarav", "Diya", "Ishaan", "Meera", "Kabir", "Ananya", "Rohan", "Sneha", "Vikram", "Pooja",
         "Arjun", "Kavya", "Nikhil", "Lakshmi", "Farhan", "Nandini", "Sai", "Tanvi", "Manoj", "Ritika"]
LAST = ["Reddy", "Sharma", "Nair", "Iyer", "Khan", "Rao", "Das", "Menon", "Varma", "Joshi", "Naidu"]
COLLEGES = ["Ramachandra College of Engineering", "Demo Institute of Technology",
            "Sample University", "Illustrative Degree College"]

TABLES_IN_DELETE_ORDER = [
    "audit_log", "approvals", "run_events", "tool_calls", "agent_tasks", "runs", "announcements",
    "checklist", "submissions", "registrations", "participants", "assignments", "people", "events",
    "teams", "venues", "workspaces"]


class Builder:
    """Helper that namespaces IDs per workspace (kreya-v1, srk-e3, ...)."""

    def __init__(self, s, ws: str, prefix: str, start: str, end: str):
        self.s, self.ws, self.prefix, self.start, self.end = s, ws, prefix, start, end
        self.counters: dict[str, int] = {}

    def nid(self, kind: str) -> str:
        self.counters[kind] = self.counters.get(kind, 0) + 1
        return f"{self.prefix}-{kind}{self.counters[kind]}"

    def add(self, table: str, id_kind: str, **values) -> str:
        identifier = self.nid(id_kind)
        self.s.insert(table, id=identifier, workspace_id=self.ws, **values)
        return identifier

    def venue(self, name, capacity, equipment, open_time="08:00", close_time="21:00"):
        return self.add("venues", "v", name=name, capacity=capacity, equipment=dumps(equipment),
                        open_time=open_time, close_time=close_time)

    def event(self, name, category, expected, equipment, minutes, venue=None, start=None, team=None):
        end = None
        if start:
            day, clock = start.split("T")
            total = int(clock[:2]) * 60 + int(clock[3:]) + minutes
            end = f"{day}T{total // 60:02d}:{total % 60:02d}"
        return self.add("events", "e", name=name, category=category, expected_participants=expected,
                        equipment=dumps(equipment), duration_min=minutes, venue_id=venue,
                        start_time=start, end_time=end, team_id=team)

    def person(self, name, kind, frm=None, to=None):
        return self.add("people", "h", name=name, kind=kind,
                        available_from=frm or f"{self.start}T08:00",
                        available_to=to or f"{self.end}T21:00")

    def assign(self, event, person, role):
        self.add("assignments", "a", event_id=event, person_id=person, role=role)

    def participant(self, name=None, email="auto", college="auto", team=None, phone="auto"):
        n = self.counters.get("p", 0)
        name = name or f"{FIRST[(n * 7 + len(self.prefix)) % len(FIRST)]} {LAST[(n * 3 + 1) % len(LAST)]}"
        if email == "auto":
            email = f"{name.lower().replace(' ', '.')}.{self.prefix}{n}@example.com"
        if college == "auto":
            college = COLLEGES[n % len(COLLEGES)]
        if phone == "auto":
            phone = f"90000{n:05d}"
        return self.add("participants", "p", name=name, email=email, college=college,
                        phone=phone, team_id=team)

    def register(self, participant, event, status="confirmed"):
        self.add("registrations", "r", participant_id=participant, event_id=event, status=status)

    def team(self, name, required, members, status="confirmed", events=()):
        team = self.add("teams", "t", name=name, required_size=required, status=status)
        for _ in range(members):
            member = self.participant(team=team)
            for event in events:
                self.register(member, event, status)
        return team

    def todo(self, title, owner, due, status="open"):
        self.add("checklist", "c", title=title, owner=owner, due_date=due, status=status)

    def announce(self, title, body, audience, count):
        self.add("announcements", "n", title=title, body=body, audience=audience,
                 recipient_count=count, send_at=None, delivery_status="published",
                 created_at=now_iso())


def workspace(s, ws, prefix, name, org, kind, description, start, end) -> Builder:
    s.insert("workspaces", id=ws, name=name, organisation=org, event_type=kind,
             description=f"[Illustrative demo data] {description}", start_date=start, end_date=end)
    return Builder(s, ws, prefix, start, end)


def seed_kreya(s):
    b = workspace(s, "kreya", "kr", "KREYA 2K27", "Ramachandra College of Engineering",
                  "Cultural fest", "Two-day cultural festival.", "2027-02-12", "2027-02-13")
    aud_a = b.venue("Auditorium A", 600, ["stage", "sound_system", "lighting", "projector"])
    aud_b = b.venue("Seminar Hall B", 180, ["stage", "sound_system", "projector"])
    lawn = b.venue("Open Air Stage", 1500, ["stage", "sound_system", "lighting"], "15:00", "22:00")
    lab = b.venue("Computer Lab 3", 60, ["computers", "network", "projector"])
    gallery = b.venue("Library Gallery", 120, ["display_boards"], "09:00", "18:00")
    b.venue("Mini Theatre", 250, ["stage", "lighting", "sound_system", "green_room"])
    day1, day2 = "2027-02-12", "2027-02-13"

    group = b.event("Group Dance Competition", "dance", 320, ["stage", "sound_system", "lighting"], 150,
                    aud_a, f"{day1}T10:00")
    solo = b.event("Solo Dance Competition", "dance", 140, ["stage", "sound_system"], 90)
    band = b.event("Battle of Bands", "music", 700, ["stage", "sound_system", "lighting"], 180)
    sing = b.event("Solo Singing Competition", "music", 150, ["stage", "sound_system"], 120,
                   aud_a, f"{day1}T11:30")          # clashes with group dance
    fashion = b.event("Fashion Show", "fashion", 450, ["stage", "lighting", "sound_system"], 120)
    photo = b.event("Photography Competition", "photography", 90, ["display_boards"], 180,
                    gallery, f"{day1}T10:00")
    game = b.event("Gaming Competition", "gaming", 80, ["computers", "network"], 240,
                   lab, f"{day2}T09:30")             # 80 people in a 60-seat lab
    b.event("Cultural Night Performances", "performance", 1200, ["stage", "sound_system", "lighting"],
            150, lawn, f"{day2}T18:00")

    judge1 = b.person("Dr. S. Padmaja", "judge")
    judge2 = b.person("Mr. R. Kiran", "judge", f"{day1}T09:00", f"{day1}T17:00")
    for event, judge in [(group, judge1), (sing, judge1), (solo, judge2), (band, judge2)]:
        b.assign(event, judge, "judge")
    for name, event in [("Harika V", group), ("Suresh B", band), ("Divya M", photo)]:
        b.assign(event, b.person(name, "volunteer"), "volunteer")
    b.person("Imran S", "volunteer")

    for name, size, members, status in [("Nritya Squad", 6, 6, "confirmed"), ("Step Syndicate", 6, 4, "pending"),
                                        ("Rhythm Collective", 8, 8, "confirmed"), ("Tandava Crew", 5, 3, "pending")]:
        b.team(name, size, members, status, events=[group])
    b.team("The Offbeats", 4, 4, "confirmed", events=[band])
    b.team("Raga Rebels", 5, 2, "pending", events=[band])
    for i, event in enumerate([solo, sing, fashion, photo, game] * 6):
        b.register(b.participant(), event, "pending" if i % 7 == 3 else "confirmed")
    b.register(b.participant(name="Meghana Test", email=None), fashion, "pending")
    b.register(b.participant(name="Pranav Sample", college=None), photo, "pending")
    dup = b.participant(name="Keerthi Demo", email="keerthi.demo@example.com")
    again = b.participant(name="Keerthi  Demo", email="KEERTHI.DEMO@example.com")
    b.register(dup, sing)
    b.register(again, sing)

    b.todo("Confirm sound vendor for Open Air Stage", "Logistics", "2027-02-05", "in_progress")
    b.todo("Print participant ID badges", "Registration desk", "2027-02-10")
    b.todo("Obtain campus security clearance", "Faculty coordinator", "2027-02-01", "done")
    b.todo("Finalise fashion show judging rubric", "Cultural committee", "2027-02-06")
    b.announce("Registrations are open", "KREYA 2K27 registrations are now open.", "all", 60)


def seed_srk(s):
    b = workspace(s, "srk", "sk", "SRK Hackathon 2026", "SRK Institute (demo)", "Technology hackathon",
                  "36-hour hackathon with judged project presentations.", "2026-12-28", "2026-12-29")
    room1 = b.venue("Demo Room 101", 30, ["projector", "network", "power"])
    room2 = b.venue("Demo Room 102", 30, ["projector", "network", "power"])
    b.venue("Demo Room 103", 24, ["projector", "power"])
    hall = b.venue("Innovation Hall", 250, ["projector", "network", "power", "sound_system", "stage"])
    day1, day2 = "2026-12-28", "2026-12-29"
    b.event("Opening Ceremony", "ceremony", 180, ["sound_system", "stage"], 60, hall, f"{day1}T09:00")

    judges = [b.person("Prof. A. Srinivas", "judge"), b.person("Ms. Priya Raman", "judge"),
              b.person("Mr. Karthik Bose", "judge", f"{day2}T09:00", f"{day2}T13:00"),
              b.person("Dr. Neha Kulkarni", "judge")]
    mentors = [b.person("Ravi Teja", "mentor"), b.person("Sana Fathima", "mentor"),
               b.person("George Paul", "mentor")]
    problems = ["Smart campus energy monitoring", "Crop disease detection from photos",
                "Accessible campus navigation", "Fraud alerts for student payments",
                "Queue-free canteen ordering"]
    # name, members, submission, venue, start, judges, mentor
    teams = [
        ("ByteForge", 4, "submitted", room1, f"{day2}T10:00", [0, 1], 0),
        ("NullPointers", 4, "submitted", room2, f"{day2}T10:00", [0, 3], 1),   # judge 0 double-booked
        ("GreenGrid", 3, "pending", room1, f"{day2}T10:30", [2, 1], 2),
        ("PixelPioneers", 2, "pending", None, None, [2, 3], 0),                # incomplete team
        ("CircuitBreakers", 4, "submitted", room1, f"{day2}T11:00", [1, 3], 1),
        ("DataDruids", 3, "pending", None, None, [0, 2], None),                # no mentor
        ("LoopLegends", 1, "pending", None, None, [1], 2),                     # incomplete team
        ("StackSmiths", 4, "submitted", room1, f"{day2}T11:00", [3], 0),       # room + judge clash
    ]
    for i, (name, members, sub, venue, start, panel, mentor) in enumerate(teams):
        status = "confirmed" if members >= 3 else "pending"
        team = b.team(name, 3, members, status)
        event = b.event(f"Presentation: {name}", "presentation", members + 4, ["projector", "power"], 30,
                        venue, start, team)
        for member in s.query("SELECT id FROM participants WHERE team_id = ?", (team,)):
            b.register(member["id"], event, status)
        for j in panel:
            b.assign(event, judges[j], "judge")
        if mentor is not None:
            b.assign(event, mentors[mentor], "mentor")
        b.add("submissions", "s", team_id=team, problem_statement=problems[i % len(problems)],
              status=sub, link=f"https://example.com/demo/{name.lower()}" if sub == "submitted" else None)
    b.todo("Arrange overnight power backup", "Infrastructure", "2026-12-27", "in_progress")
    b.todo("Share judging rubric with all panels", "Jury coordinator", "2026-12-26")
    b.todo("Set up Wi-Fi vouchers for teams", "Network team", "2026-12-27")
    b.announce("Problem statements released", "All problem statements are now available.", "all", 25)


def seed_technova(s):
    b = workspace(s, "technova", "tn", "TECHNOVA 2027", "Department of CSE (demo)", "Technical symposium",
                  "Workshops, paper presentations, coding and project expo.", "2027-03-18", "2027-03-19")
    sem = b.venue("CV Raman Seminar Hall", 200, ["projector", "sound_system"])
    lab1 = b.venue("AI Lab", 45, ["computers", "network", "projector"])
    lab2 = b.venue("Systems Lab", 70, ["computers", "network", "projector"])
    expo = b.venue("Exhibition Corridor", 300, ["display_boards", "power"])
    b.venue("Board Room", 40, ["projector"])
    day1, day2 = "2027-03-18", "2027-03-19"
    keynote = b.event("Guest Lecture: Responsible AI", "guest_lecture", 190, ["projector", "sound_system"],
                      60, sem, f"{day1}T09:30")
    ml = b.event("Workshop: Applied Machine Learning", "workshop", 60, ["computers", "network"], 180,
                 lab1, f"{day1}T11:00")                 # 60 in a 45-seat lab
    iot = b.event("Workshop: IoT Prototyping", "workshop", 40, ["computers", "power"], 180)  # no lab has both
    paper = b.event("Paper Presentations", "paper", 80, ["projector"], 150, sem, f"{day1}T10:00")  # clash
    code = b.event("Coding Sprint", "coding", 65, ["computers", "network"], 120, lab2, f"{day2}T10:00")
    exhibit = b.event("Project Exhibition", "exhibition", 220, ["display_boards", "power"], 240,
                      expo, f"{day2}T09:00")
    talk = b.event("Technical Session: Cloud Security", "technical_session", 110, ["projector"], 90)
    speaker = b.person("Dr. Vandana Pillai", "speaker", f"{day1}T09:00", f"{day1}T13:00")
    speaker2 = b.person("Mr. Aditya Sen", "speaker", f"{day2}T13:00", f"{day2}T17:00")
    judge = b.person("Prof. M. Hussain", "judge")
    b.assign(keynote, speaker, "speaker")
    b.assign(talk, speaker2, "speaker")
    b.assign(paper, judge, "judge")
    b.assign(exhibit, judge, "judge")
    b.assign(ml, b.person("Lab Volunteer Team", "volunteer"), "volunteer")
    for i, event in enumerate([ml, iot, paper, code, talk, keynote] * 5):
        b.register(b.participant(), event, "pending" if i % 6 == 1 else "confirmed")
    b.team("Kernel Panic", 3, 3, events=[code])
    b.team("Query Quartet", 4, 3, "pending", events=[exhibit])
    b.register(b.participant(name="Incomplete Record", email=None, phone=None), iot, "pending")
    b.todo("Collect final paper submissions", "Paper committee", "2027-03-05")
    b.todo("Install ML workshop software images", "Lab staff", "2027-03-15", "in_progress")
    b.todo("Book guest lecturer travel", "Faculty coordinator", "2027-03-01", "done")


def seed_connect(s):
    b = workspace(s, "connect", "cc", "Campus Connect", "Student Council (demo)",
                  "Student leadership and networking summit",
                  "One-day summit of speakers, panels, workshops and networking.", "2027-04-09", "2027-04-09")
    main = b.venue("Convocation Hall", 500, ["stage", "sound_system", "projector", "microphones"])
    loft = b.venue("Collaboration Loft", 80, ["projector", "movable_seating"])
    court = b.venue("Central Courtyard", 350, ["sound_system", "catering_area"])
    b.venue("Council Room", 35, ["projector", "movable_seating"])
    d = "2027-04-09"
    opening = b.event("Keynote: Leading Without a Title", "keynote", 380, ["stage", "microphones"], 60,
                      main, f"{d}T09:30")
    panel = b.event("Panel: Campus to Career", "panel", 260, ["stage", "microphones"], 75, main, f"{d}T11:00")
    lead = b.event("Workshop: Facilitating Teams", "leadership_workshop", 70,
                   ["projector", "movable_seating"], 90, loft, f"{d}T11:00")
    speak = b.event("Workshop: Public Speaking", "leadership_workshop", 75,
                    ["projector", "movable_seating"], 90, loft, f"{d}T11:30")     # loft clash
    mixer = b.event("Networking Lunch", "networking", 420, ["catering_area"], 75, court, f"{d}T12:45")
    closing = b.event("Panel: Women in Leadership", "panel", 200, ["stage", "microphones"], 75)
    s1 = b.person("Ms. Aparna Ghosh", "speaker")
    s2 = b.person("Mr. Joseph Mathew", "speaker", f"{d}T09:00", f"{d}T11:30")   # leaves before panel ends
    s3 = b.person("Dr. Ritu Malhotra", "speaker", f"{d}T13:00", f"{d}T18:00")
    for event, speaker in [(opening, s1), (panel, s2), (panel, s1), (lead, s1), (closing, s3)]:
        b.assign(event, speaker, "speaker")            # s1 is in the panel and the workshop at once
    for name, event in [("Sowmya K", opening), ("Abdul R", mixer), ("Teja P", lead)]:
        b.assign(event, b.person(name, "volunteer"), "volunteer")
    b.person("Bhavana L", "volunteer")
    for i, event in enumerate([opening, panel, lead, speak, mixer, closing] * 7):
        b.register(b.participant(), event, "pending" if i % 9 == 4 else "confirmed")
    b.todo("Send speaker briefing notes", "Speaker liaison", "2027-04-02")
    b.todo("Confirm lunch headcount with caterer", "Hospitality", "2027-04-05")
    b.todo("Assign volunteers to public speaking workshop", "Volunteer lead", "2027-04-01")
    b.announce("Save the date", "Campus Connect is on 9 April.", "all", 42)


def seed(db: Database, reset: bool = False) -> bool:
    """Returns True when data was loaded."""
    db.initialise()
    with db.transaction() as s:
        if reset:
            for table in TABLES_IN_DELETE_ORDER:
                s.execute(f"DELETE FROM {table}")
        if s.one("SELECT 1 FROM workspaces LIMIT 1"):
            return False
        for loader in (seed_kreya, seed_srk, seed_technova, seed_connect):
            loader(s)
    return True


if __name__ == "__main__":
    database = Database(load_settings().db_path)
    loaded = seed(database, reset="--reset" in sys.argv)
    print(f"Database: {database.path}")
    print("Demo data loaded." if loaded else "Data already present (use --reset to reload).")
