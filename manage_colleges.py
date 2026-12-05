import argparse
import glob
import json
import os
import shutil
from datetime import datetime

JSON_FILE = "college_data.json"
BACKUP_DIR = ".college_backups"


def load_data():
    if not os.path.exists(JSON_FILE):
        return {
            "metrics_descriptions": {},
            "default_weights": {},
            "school_ratings": {},
            "schools": [],
        }
    with open(JSON_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("metrics_descriptions", {})
    data.setdefault("default_weights", {})
    data.setdefault("school_ratings", {})
    data.setdefault("schools", [])
    return data


def save_data(data):
    if os.path.exists(JSON_FILE):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(BACKUP_DIR, f"college_data_{stamp}.json")
        shutil.copy2(JSON_FILE, backup_path)
        backups = sorted(glob.glob(os.path.join(BACKUP_DIR, "college_data_*.json")))
        for old in backups[:-10]:
            os.remove(old)

    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Saved changes to {JSON_FILE} (rolling backup stored in {BACKUP_DIR}/).")


def get_metric_keys(data):
    if data.get("metrics_descriptions"):
        return list(data["metrics_descriptions"].keys())
    if data.get("default_weights"):
        return list(data["default_weights"].keys())
    for entry in data.get("school_ratings", {}).values():
        if entry.get("ratings"):
            return list(entry["ratings"].keys())
    return ["Biochem / Bio", "Env. Engineering", "Campus & Town", "Outdoors", "Weather", "Spirit & Social", "Access & Culture"]


def resolve_school(data, query):
    """Matches a school by number (1-based), code (UA), mascot (Wildcats), or partial official name."""
    schools = data.get("schools", [])
    q = str(query).strip()
    if not q or not schools:
        return None

    if q.isdigit():
        idx = int(q) - 1
        if 0 <= idx < len(schools):
            return schools[idx]

    q_lower = q.lower()
    for s in schools:
        if s["school"].lower() == q_lower:
            return s
    for s in schools:
        if s.get("mascot", "").lower() == q_lower:
            return s
    for s in schools:
        official = s.get("profile", {}).get("official_name", "").lower()
        if q_lower in official or q_lower in s["school"].lower():
            return s
    return None


def resolve_metric(data, query):
    """Matches a metric by number (1-based), exact name, or partial case-insensitive substring."""
    metrics = get_metric_keys(data)
    q = str(query).strip()
    if not q or not metrics:
        return None

    if q.isdigit():
        idx = int(q) - 1
        if 0 <= idx < len(metrics):
            return metrics[idx]

    q_lower = q.lower()
    for m in metrics:
        if m.lower() == q_lower:
            return m
    for m in metrics:
        if q_lower in m.lower():
            return m
    return None


def pick_school_prompt(data, prompt_text="Select school (number, code, or name): "):
    schools = data.get("schools", [])
    if not schools:
        print("No schools found in database.")
        return None
    for i, s in enumerate(schools, 1):
        official = s.get("profile", {}).get("official_name", s["school"])
        mascot = s.get("mascot", "")
        label = f"{official} ({mascot})" if mascot else official
        print(f"  {i}. {s['school']:<6} - {label} [{s.get('location', '')}]")
    choice = input(prompt_text).strip()
    if not choice:
        return None
    school = resolve_school(data, choice)
    if not school:
        print(f"Could not match school '{choice}'.")
    return school


def pick_metric_prompt(data, prompt_text="Select metric (number or name): "):
    metrics = get_metric_keys(data)
    if not metrics:
        print("No metrics found.")
        return None
    for i, m in enumerate(metrics, 1):
        w = data.get("default_weights", {}).get(m, 0)
        print(f"  {i}. {m} (weight: {w}%)")
    choice = input(prompt_text).strip()
    if not choice:
        return None
    metric = resolve_metric(data, choice)
    if not metric:
        print(f"Could not match metric '{choice}'.")
    return metric


def compute_weighted_score(data, school_code):
    weights = data.get("default_weights", {})
    ratings = data.get("school_ratings", {}).get(school_code, {}).get("ratings", {})
    total_w = sum(weights.values())
    if not total_w or not ratings:
        return 0.0
    weighted = sum(ratings.get(m, 0) * w for m, w in weights.items())
    return round(weighted / total_w, 2)


def show_leaderboard(data):
    metrics = get_metric_keys(data)
    weights = data.get("default_weights", {})
    schools = data.get("schools", [])
    if not schools:
        print("No schools in database.")
        return

    ranked = []
    for s in schools:
        code = s["school"]
        score = compute_weighted_score(data, code)
        ranked.append((score, s))
    ranked.sort(key=lambda item: item[0], reverse=True)

    short_headers = [m[:6] for m in metrics]
    header = f"{'Rank':<5} {'School':<7} {'Mascot':<11} {'Score':<6} " + " ".join(f"{h:<6}" for h in short_headers)
    print("\n--- Current Weighted Leaderboard ---")
    print("Weights: " + ", ".join(f"{m} {weights.get(m, 0)}%" for m in metrics))
    print("-" * len(header))
    print(header)
    print("-" * len(header))

    for rank, (score, s) in enumerate(ranked, 1):
        code = s["school"]
        r_map = data.get("school_ratings", {}).get(code, {}).get("ratings", {})
        vals = " ".join(f"{str(r_map.get(m, '-')):<6}" for m in metrics)
        print(f"#{rank:<4} {code:<7} {s.get('mascot', ''):<11} {score:<6.2f} {vals}")


def rate_interactive(data, school_query=None, metric_query=None):
    """Score either one school across all metrics OR one metric across all schools."""
    metrics = get_metric_keys(data)

    if metric_query:
        metric = resolve_metric(data, metric_query)
        if not metric:
            print(f"Metric '{metric_query}' not found.")
            return
        print(f"\n--- Rating '{metric}' Across All Schools (1-5 whole numbers, Enter to keep) ---")
        print(f"Definition: {data.get('metrics_descriptions', {}).get(metric, '')}\n")
        for s in data["schools"]:
            code = s["school"]
            entry = data["school_ratings"].setdefault(code, {"ratings": {}, "details": {}})
            curr_r = entry["ratings"].get(metric, 3)
            curr_d = entry["details"].get(metric, "")
            raw_r = input(f"  {code:<6} ({s.get('mascot', '')}) [current: {curr_r}]: ").strip()
            if raw_r:
                if raw_r.isdigit() and 1 <= int(raw_r) <= 5:
                    entry["ratings"][metric] = int(raw_r)
                else:
                    print("    Skipped (must be an integer 1-5).")
            raw_d = input(f"         Detail [{curr_d[:55]}...]: ").strip()
            if raw_d:
                entry["details"][metric] = raw_d
        save_data(data)
        show_leaderboard(data)
        return

    if school_query:
        school = resolve_school(data, school_query)
    else:
        print("\n--- Quick Rate Mode ---")
        print("  1. Rate ONE school across all metrics")
        print("  2. Rate ONE metric across all schools (best for relative ranking)")
        mode = input("Choose 1 or 2 [1]: ").strip() or "1"
        if mode == "2":
            m = pick_metric_prompt(data)
            if m:
                rate_interactive(data, metric_query=m)
            return
        school = pick_school_prompt(data)

    if not school:
        return

    code = school["school"]
    entry = data["school_ratings"].setdefault(code, {"ratings": {}, "details": {}})
    print(f"\n--- Rating {code} ({school.get('profile', {}).get('official_name', '')}) ---")
    print("Enter integer 1-5 (or press Enter to keep current value):\n")

    for m in metrics:
        curr_r = entry["ratings"].get(m, 3)
        curr_d = entry["details"].get(m, "")
        raw_r = input(f"  {m:<18} [current: {curr_r}]: ").strip()
        if raw_r:
            if raw_r.isdigit() and 1 <= int(raw_r) <= 5:
                entry["ratings"][m] = int(raw_r)
            else:
                print("    Invalid rating (must be 1-5); kept existing.")
        raw_d = input(f"    Detail [{curr_d[:60]}...]: ").strip()
        if raw_d:
            entry["details"][m] = raw_d

    save_data(data)
    show_leaderboard(data)


def edit_weights_interactive(data):
    metrics = get_metric_keys(data)
    weights = data.setdefault("default_weights", {})
    print("\n--- Edit Default Weights (Press Enter to keep current) ---")
    for m in metrics:
        curr = weights.get(m, 0)
        raw = input(f"  {m:<18} [{curr}%]: ").strip().rstrip("%")
        if raw:
            try:
                weights[m] = int(round(float(raw)))
            except ValueError:
                print("    Invalid number; kept existing.")

    total = sum(weights.get(m, 0) for m in metrics)
    print(f"\nTotal weight = {total}%")
    if total != 100 and total > 0:
        norm = input("Normalize weights to sum to 100%? (Y/n): ").strip().lower()
        if norm != "n":
            scaled = {m: round((weights.get(m, 0) / total) * 100) for m in metrics}
            diff = 100 - sum(scaled.values())
            top_m = max(metrics, key=lambda m: scaled[m])
            scaled[top_m] += diff
            data["default_weights"] = scaled
            print("Normalized weights:", scaled)

    save_data(data)
    show_leaderboard(data)


def edit_school_facts_interactive(data, school_query=None):
    school = resolve_school(data, school_query) if school_query else pick_school_prompt(data)
    if not school:
        return

    code = school["school"]
    prof = school.setdefault("profile", {})
    acad = prof.setdefault("academics", {})
    links = prof.setdefault("links", {})
    cds = school.setdefault("cds_2025_2026", {})
    enroll = cds.setdefault("enrollment", {})
    admit = cds.setdefault("admissions", {})
    gpa = cds.setdefault("gpa", {})
    bill = cds.setdefault("billable_annual", {})
    out = cds.setdefault("outcomes", {})

    while True:
        print(f"\n--- Edit Reference Facts: {code} ({prof.get('official_name', '')}) ---")
        print("  1. Basic Info (mascot, location, official_name, calendar, cost_notes)")
        print("  2. Campus & Lifestyle Text (topology, neighborhood, housing, transit, airport, medical)")
        print("  3. Academics Text (carnegie, biology_and_pre_med, flagship_programs)")
        print("  4. Media & Links (photos 1-3, video, logo, official/admissions/bio URLs)")
        print("  5. CDS 2025-2026 Stats (enrollment, admit %, avg GPA, retention, grad rates, ratio)")
        print("  6. Billable Annual Costs (in-state, out-of-state, fees, room & board)")
        print("  7. Done / Back")

        sec = input("Choose section (1-7): ").strip()
        if sec == "7" or not sec:
            break

        fields = []
        if sec == "1":
            fields = [
                (school, "mascot", "Mascot"),
                (school, "location", "Location"),
                (prof, "official_name", "Official Name"),
                (prof, "academic_calendar", "Calendar (Semester/Quarter)"),
                (school, "cost_notes", "Cost Notes"),
            ]
        elif sec == "2":
            fields = [
                (prof, "topology", "Topology & Outdoors"),
                (prof, "neighborhood_vibe", "Neighborhood Vibe"),
                (prof, "housing_status", "Housing Status"),
                (prof, "transit_options", "Transit Options"),
                (prof, "airport_distance", "Airport Distance"),
                (prof, "medical_access", "Medical Access"),
            ]
        elif sec == "3":
            fields = [
                (acad, "carnegie_classification", "Carnegie Classification"),
                (acad, "biology_and_pre_med", "Biology & Pre-Med"),
                (acad, "environmental_engineering", "Environmental Engineering"),
                (acad, "flagship_programs", "Flagship Programs"),
            ]
        elif sec == "4":
            fields = [
                (prof, "photo_1", "Photo 1 URL"),
                (prof, "photo_2", "Photo 2 URL"),
                (prof, "photo_3", "Photo 3 URL"),
                (prof, "video_url", "YouTube Embed URL"),
                (prof, "school_logo", "School Logo URL"),
                (links, "official", "Official Site URL"),
                (links, "admissions", "Admissions URL"),
                (links, "bio_dept", "Biochem/Bio Dept URL"),
                (links, "env_eng_dept", "Env. Engineering Dept URL"),
            ]
        elif sec == "5":
            fields = [
                (enroll, "undergraduate", "Undergrad Enrollment (int)"),
                (enroll, "graduate", "Graduate Enrollment (int)"),
                (admit, "acceptance_rate_pct", "Acceptance Rate % (float)"),
                (gpa, "average_hs_gpa", "Average HS GPA (float)"),
                (out, "first_year_retention_pct", "1st-Year Retention % (float)"),
                (out, "grad_rate_4yr_pct", "4-Year Grad Rate % (float)"),
                (out, "grad_rate_6yr_pct", "6-Year Grad Rate % (float)"),
                (out, "student_to_faculty_ratio", "Student-to-Faculty Ratio"),
            ]
        elif sec == "6":
            fields = [
                (bill, "tuition_in_state", "In-State Tuition (int)"),
                (bill, "tuition_out_of_state", "Out-of-State Tuition (int)"),
                (bill, "required_fees", "Required Fees (int)"),
                (bill, "room_and_board", "Room & Board (int)"),
            ]
        else:
            print("Invalid section.")
            continue

        print("\nPress Enter to keep existing value:")
        for target_dict, key, label in fields:
            curr = target_dict.get(key, "")
            raw = input(f"  {label} [{curr}]: ").strip()
            if raw:
                if "(int)" in label:
                    try:
                        target_dict[key] = int(raw.replace(",", "").replace("$", ""))
                    except ValueError:
                        print("    Invalid integer; skipped.")
                elif "(float)" in label:
                    try:
                        target_dict[key] = float(raw.replace("%", ""))
                    except ValueError:
                        print("    Invalid number; skipped.")
                else:
                    target_dict[key] = raw
        save_data(data)


def add_school_interactive(data):
    print("\n--- Add New School ---")
    code = input("School Code (e.g., UCLA): ").strip().upper()
    if not code:
        print("Cancelled.")
        return
    if resolve_school(data, code):
        print(f"School '{code}' already exists.")
        return

    official_name = input("Official Name (e.g., University of California, Los Angeles): ").strip() or code
    mascot = input("Mascot (e.g., Bruins): ").strip()
    location = input("Location (e.g., Los Angeles, CA): ").strip() or "Unknown"

    metrics = get_metric_keys(data)
    ratings = {}
    details = {}
    print("\nEnter 1-5 ratings (default 3) and short descriptions:")
    for m in metrics:
        raw_r = input(f"  [{m}] Rating (1-5) [3]: ").strip()
        ratings[m] = int(raw_r) if raw_r.isdigit() and 1 <= int(raw_r) <= 5 else 3
        details[m] = input(f"  [{m}] Detail: ").strip() or f"Details pending for {m}."

    data["school_ratings"][code] = {"ratings": ratings, "details": details}
    data["schools"].append({
        "school": code,
        "mascot": mascot,
        "location": location,
        "profile": {
            "official_name": official_name,
            "academic_calendar": "Semester",
            "photo_1": "",
            "photo_2": "",
            "photo_3": "",
            "video_url": "",
            "school_logo": "",
            "topology": "",
            "airport_distance": "",
            "transit_options": "",
            "neighborhood_vibe": "",
            "housing_status": "",
            "medical_access": "",
            "academics": {
                "carnegie_classification": "R1 Doctoral University",
                "biology_and_pre_med": "",
                "environmental_engineering": "",
                "flagship_programs": "Biochemistry",
            },
            "links": {
                "official": "",
                "admissions": "",
                "bio_dept": "",
                "env_eng_dept": "",
            },
        },
        "cost_notes": "",
        "cds_2025_2026": {
            "enrollment": {"undergraduate": 0, "graduate": 0},
            "admissions": {"acceptance_rate_pct": 0.0},
            "gpa": {
                "average_hs_gpa": 0.0,
                "distribution_pct": {
                    "4.0": 0.0,
                    "3.75-3.99": 0.0,
                    "3.50-3.74": 0.0,
                    "3.25-3.49": 0.0,
                    "3.00-3.24": 0.0,
                    "below_3.0": 0.0,
                },
            },
            "billable_annual": {
                "tuition_in_state": 0,
                "tuition_out_of_state": 0,
                "required_fees": 0,
                "room_and_board": 0,
            },
            "outcomes": {
                "first_year_retention_pct": 0.0,
                "grad_rate_4yr_pct": 0.0,
                "grad_rate_6yr_pct": 0.0,
                "student_to_faculty_ratio": "N/A",
            },
        },
    })
    save_data(data)
    print(f"Added {code}. Use 'Edit School Facts' to fill in profile & CDS stats.")


def delete_schools_interactive(data, identifiers=None):
    schools = data.get("schools", [])
    if not schools:
        print("No schools in database.")
        return

    if not identifiers:
        print("\n--- Delete Schools ---")
        for i, s in enumerate(schools, 1):
            print(f"  {i}. {s['school']} ({s.get('profile', {}).get('official_name', '')})")
        raw = input("Enter numbers or codes separated by commas (e.g., 2, ASU): ").strip()
        if not raw:
            return
        identifiers = [t.strip() for t in raw.split(",") if t.strip()]

    matched = []
    for token in identifiers:
        s = resolve_school(data, token)
        if s and s not in matched:
            matched.append(s)
        elif not s:
            print(f"Could not find '{token}'.")

    if not matched:
        return

    print("\nAbout to DELETE:")
    for s in matched:
        print(f"  - {s['school']} ({s.get('profile', {}).get('official_name', '')})")
    if input("Type 'yes' to confirm: ").strip().lower() != "yes":
        print("Cancelled.")
        return

    remove_codes = {s["school"] for s in matched}
    data["schools"] = [s for s in schools if s["school"] not in remove_codes]
    for code in remove_codes:
        data["school_ratings"].pop(code, None)
    save_data(data)


def manage_metrics_interactive(data):
    while True:
        print("\n--- Manage Metrics ---")
        metrics = get_metric_keys(data)
        for i, m in enumerate(metrics, 1):
            w = data.get("default_weights", {}).get(m, 0)
            desc = data.get("metrics_descriptions", {}).get(m, "")
            print(f"  {i}. {m} ({w}%) - {desc[:60]}")
        print("\n  A. Add a new metric (e.g., Cost)")
        print("  R. Rename an existing metric")
        print("  D. Delete a metric")
        print("  B. Back")

        cmd = input("Choose option: ").strip().upper()
        if cmd == "B" or not cmd:
            break
        elif cmd == "A":
            name = input("New metric name: ").strip()
            if not name:
                continue
            desc = input("Metric description: ").strip() or f"Evaluation metric for {name}."
            raw_w = input("Default weight % [10]: ").strip().rstrip("%")
            weight = int(raw_w) if raw_w.isdigit() else 10
            data["metrics_descriptions"][name] = desc
            data["default_weights"][name] = weight
            for s in data["schools"]:
                entry = data["school_ratings"].setdefault(s["school"], {"ratings": {}, "details": {}})
                entry["ratings"].setdefault(name, 3)
                entry["details"].setdefault(name, f"Details pending for {name}.")
            save_data(data)
        elif cmd == "R":
            old_m = pick_metric_prompt(data, "Select metric to rename: ")
            if not old_m:
                continue
            new_m = input(f"New name for '{old_m}': ").strip()
            if not new_m or new_m == old_m:
                continue
            data["metrics_descriptions"][new_m] = data["metrics_descriptions"].pop(old_m, "")
            if old_m in data["default_weights"]:
                data["default_weights"][new_m] = data["default_weights"].pop(old_m)
            for entry in data["school_ratings"].values():
                if old_m in entry.get("ratings", {}):
                    entry["ratings"][new_m] = entry["ratings"].pop(old_m)
                if old_m in entry.get("details", {}):
                    entry["details"][new_m] = entry["details"].pop(old_m)
            save_data(data)
        elif cmd == "D":
            target = pick_metric_prompt(data, "Select metric to delete: ")
            if not target:
                continue
            if input(f"Delete '{target}' everywhere? (yes/no): ").strip().lower() != "yes":
                continue
            data["metrics_descriptions"].pop(target, None)
            data["default_weights"].pop(target, None)
            for entry in data["school_ratings"].values():
                entry.get("ratings", {}).pop(target, None)
                entry.get("details", {}).pop(target, None)
            save_data(data)


def inspect_school(data, school_query=None):
    school = resolve_school(data, school_query) if school_query else pick_school_prompt(data)
    if not school:
        return
    code = school["school"]
    combined = {
        "school": code,
        "mascot": school.get("mascot", ""),
        "location": school.get("location", ""),
        "weighted_score": compute_weighted_score(data, code),
        **data.get("school_ratings", {}).get(code, {}),
        "profile": school.get("profile", {}),
        "cost_notes": school.get("cost_notes", ""),
        "cds_2025_2026": school.get("cds_2025_2026", {}),
    }
    print(json.dumps(combined, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(
        description="User-friendly College Comparison JSON Manager (run with no flags for interactive menu)."
    )
    parser.add_argument("--rank", action="store_true", help="Show the current weighted leaderboard.")
    parser.add_argument("--rate", nargs="?", const="__PROMPT__", metavar="SCHOOL_OR_METRIC", help="Rate a school or a metric (1-5).")
    parser.add_argument("--edit", nargs="?", const="__PROMPT__", metavar="SCHOOL", help="Edit reference facts/CDS stats for a school.")
    parser.add_argument("--weights", action="store_true", help="Edit default metric weights.")
    parser.add_argument("--metrics", action="store_true", help="Add, rename, or delete metrics.")
    parser.add_argument("--view", nargs="?", const="__PROMPT__", metavar="SCHOOL", help="Print full combined JSON for one school.")
    parser.add_argument("--add", action="store_true", help="Add a new school interactively.")
    parser.add_argument("--delete", nargs="*", metavar="SCHOOL", help="Delete one or more schools.")
    args = parser.parse_args()

    data = load_data()

    if args.rank:
        show_leaderboard(data)
        return
    if args.rate is not None:
        if args.rate == "__PROMPT__":
            rate_interactive(data)
        elif resolve_metric(data, args.rate) and not resolve_school(data, args.rate):
            rate_interactive(data, metric_query=args.rate)
        else:
            rate_interactive(data, school_query=args.rate)
        return
    if args.edit is not None:
        edit_school_facts_interactive(data, None if args.edit == "__PROMPT__" else args.edit)
        return
    if args.weights:
        edit_weights_interactive(data)
        return
    if args.metrics:
        manage_metrics_interactive(data)
        return
    if args.view is not None:
        inspect_school(data, None if args.view == "__PROMPT__" else args.view)
        return
    if args.add:
        add_school_interactive(data)
        return
    if args.delete is not None:
        delete_schools_interactive(data, args.delete if args.delete else None)
        return

    # Default: Interactive Menu
    while True:
        print("\n=== College Comparison Manager ===")
        print("  1. View Weighted Leaderboard")
        print("  2. Quick Rate (Score a School OR Score a Metric across all schools)")
        print("  3. Edit Default Weights")
        print("  4. Edit School Facts / CDS Stats / Links")
        print("  5. Manage Metrics (Add / Rename / Delete)")
        print("  6. Inspect Full School JSON")
        print("  7. Add New School")
        print("  8. Delete School(s)")
        print("  9. Exit")

        choice = input("Select (1-9): ").strip()
        data = load_data()

        if choice == "1":
            show_leaderboard(data)
        elif choice == "2":
            rate_interactive(data)
        elif choice == "3":
            edit_weights_interactive(data)
        elif choice == "4":
            edit_school_facts_interactive(data)
        elif choice == "5":
            manage_metrics_interactive(data)
        elif choice == "6":
            inspect_school(data)
        elif choice == "7":
            add_school_interactive(data)
        elif choice == "8":
            delete_schools_interactive(data)
        elif choice == "9" or not choice:
            break
        else:
            print("Enter a number from 1 to 9.")


if __name__ == "__main__":
    main()