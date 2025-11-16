import streamlit as st
import sqlite3
import os
import hashlib
import json
import datetime
import uuid
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

# ------------------- Setup -------------------
if not os.path.exists("uploads"):
    os.makedirs("uploads")

DB_NAME = "tanielu_family_archive.db"
conn = sqlite3.connect(DB_NAME, check_same_thread=False)
c = conn.cursor()

# Create tables
c.execute('''CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL)''')

c.execute('''CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    photo_date TEXT,
    location TEXT,
    uploader_id INTEGER,
    upload_date TEXT DEFAULT (datetime('now')),
    file_path TEXT NOT NULL,
    people TEXT,
    tags TEXT,
    FOREIGN KEY(uploader_id) REFERENCES users(id))''')

conn.commit()

# Password hashing (simple SHA256 - fine for demo)
def hash_password(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

# Seed demo accounts if DB is empty
c.execute("SELECT COUNT(*) FROM users")
if c.fetchone()[0] == 0:
    demo_accounts = [
        ("john@tanielu.com", "demo123", "John Tanielu", "Father"),
        ("mary@tanielu.com", "demo123", "Mary Tanielu", "Mother"),
        ("sarah@tanielu.com", "demo123", "Sarah Tanielu", "Daughter"),
        ("david@tanielu.com", "demo123", "David Tanielu", "Son"),
        ("lisa@tanielu.com", "demo123", "Lisa Tanielu", "Grandmother"),
    ]
    for email, pw, name, role in demo_accounts:
        c.execute("INSERT INTO users (email, password, name, role) VALUES (?, ?, ?, ?)",
                  (email, hash_password(pw), name, role))
    conn.commit()

# ------------------- Helpers -------------------
def get_all_users():
    c.execute("SELECT id, name, role FROM users")
    return c.fetchall()

def get_all_photos():
    c.execute("""SELECT p.id, p.title, p.description, p.photo_date, p.location,
                        u.name, u.role, p.file_path, p.people, p.tags, p.upload_date
                 FROM photos p
                 JOIN users u ON p.uploader_id = u.id
                 ORDER BY p.photo_date DESC, p.upload_date DESC""")
    return c.fetchall()

def extract_exif_date(uploaded_file):
    try:
        image = Image.open(uploaded_file)
        exif_data = image._getexif()
        if exif_data:
            for tag_id, value in exif_data.items():
                tag = TAGS.get(tag_id, tag_id)
                if tag == "DateTimeOriginal":
                    return datetime.datetime.strptime(value, "%Y:%m:%d %H:%M:%S").date()
    except:
        pass
    return None

# ------------------- App -------------------
st.set_page_config(page_title="Tanielu Family Story", layout="centered")
st.title("🖼️ Tanielu Family Story Archive")
st.caption("A private, shared home for your family's photos and memories")

# Login / Register
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Login")
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            login_btn = st.form_submit_button("Login")
            if login_btn:
                hashed = hash_password(password)
                c.execute("SELECT id, name, role FROM users WHERE email=? AND password=?", (email, hashed))
                user = c.fetchone()
                if user:
                    st.session_state.user_id, st.session_state.user_name, st.session_state.user_role = user
                    st.session_state.logged_in = True
                    st.success("Logged in!")
                    st.rerun()
                else:
                    st.error("Invalid email or password")
    with col2:
        st.subheader("Register New Family Member")
        with st.form("register_form"):
            new_name = st.text_input("Full Name")
            new_email = st.text_input("Email")
            new_pw = st.text_input("Password", type="password")
            role_options = ["Father", "Mother", "Son", "Daughter", "Grandfather", "Grandmother", "Uncle", "Aunt", "Cousin", "Other"]
            new_role = st.selectbox("Your role in the Tanielu family", role_options)
            if new_role == "Other":
                new_role = st.text_input("Specify your role")
            reg_btn = st.form_submit_button("Create Account")
            if reg_btn:
                if new_name and new_email and new_pw and new_role:
                    try:
                        c.execute("INSERT INTO users (email, password, name, role) VALUES (?, ?, ?, ?)",
                                  (new_email, hash_password(new_pw), new_name, new_role))
                        conn.commit()
                        st.success("Account created! You can now login.")
                    except sqlite3.IntegrityError:
                        st.error("Email already exists")
                else:
                    st.error("Please fill all fields")
    st.stop()

# ------------------- Logged-in UI -------------------
st.sidebar.success(f"Welcome {st.session_state.user_name} ({st.session_state.user_role})")
if st.sidebar.button("Logout"):
    st.session_state.logged_in = False
    st.rerun()

family_members = {row[0]: f"{row[1]} ({row[2]})" for row in get_all_users()}
member_options = list(family_members.values())

# Upload Section
with st.expander("📤 Upload New Memory", expanded=True):
    with st.form("upload"):
        title = st.text_input("Title *", placeholder="Sarah's 5th Birthday")
        description = st.text_area("Story / Description")
        uploaded_file = st.file_uploader("Photo *", type=["jpg", "jpeg", "png", "webp"])
        collage = st.checkbox("This is a collage / scanned page with multiple photos")
        if collage:
            st.info("🚀 In the full production version, AI will automatically detect and separate each photo.")
        
        suggested_date = None
        if uploaded_file:
            suggested_date = extract_exif_date(uploaded_file)
            if suggested_date:
                st.success(f"EXIF date detected: {suggested_date}")
        
        photo_date = st.date_input("Date the photo was taken", value=suggested_date or datetime.date.today())
        location = st.text_input("Location (optional)", placeholder="Auckland, New Zealand")
        tagged = st.multiselect("Tag family members in this photo", options=member_options)
        tags = st.text_input("Additional tags (comma-separated)", placeholder="beach, christmas, 2020")
        
        submitted = st.form_submit_button("Save Memory")
        if submitted:
            if not title or not uploaded_file:
                st.error("Title and photo are required")
            else:
                # Save file
                ext = uploaded_file.name.split(".")[-1].lower()
                filename = f"{uuid.uuid4()}.{ext}"
                filepath = os.path.join("uploads", filename)
                with open(filepath, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                # Prepare people IDs
                tagged_ids = []
                for display_name in tagged:
                    for uid, disp in family_members.items():
                        if disp == display_name:
                            tagged_ids.append(uid)
                
                tag_list = [t.strip() for t in tags.split(",") if t.strip()]
                
                c.execute("""INSERT INTO photos
                            (title, description, photo_date, location, uploader_id, file_path, people, tags)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                          (title, description, str(photo_date), location,
                           st.session_state.user_id, filepath,
                           json.dumps(tagged_ids), json.dumps(tag_list)))
                conn.commit()
                st.success("Memory saved to the family archive!")
                st.balloons()
                st.rerun()

# Search
search = st.text_input("🔍 Search titles, stories, locations, tags, and people")
view = st.radio("View", ["Timeline", "Grid"], horizontal=True)

photos = get_all_photos()

# Filter by search
if search:
    lower_search = search.lower()
    filtered = []
    for p in photos:
        text = f"{p[1]} {p[2]} {p[4]} {p[5]} {p[6]} ".lower()
        people_names = " ".join([family_members.get(pid, "") for pid in json.loads(p[8] or "[]")])
        tags_text = " ".join(json.loads(p[9] or "[]"))
        if (lower_search in text or lower_search in people_names.lower() or lower_search in tags_text.lower()):
            filtered.append(p)
    photos = filtered

# UNIQUE FEATURE: On This Day
today = datetime.date.today()
on_this_day_photos = []
for p in get_all_photos():
    if p[3]:  # photo_date
        pd = datetime.datetime.strptime(p[3], "%Y-%m-%d").date()
        if pd.month == today.month and pd.day == today.day and pd.year != today.year:
            on_this_day_photos.append(p)

if on_this_day_photos:
    st.markdown(f"### 🌅 On This Day – {today.strftime('%B %d')}")
    cols = st.columns(4)
    for idx, p in enumerate(on_this_day_photos[-8:]):  # last 8 memories
        with cols[idx % 4]:
            st.image(p[7], use_column_width=True)
            st.caption(f"{p[1]} ({p[3][:4]})")

# Main content
if view == "Timeline":
    for photo in photos:
        with st.expander(f"📅 {photo[3] or 'No date'} – {photo[1]} – by {photo[5]} ({photo[6]})"):
            col1, col2 = st.columns([2, 1])
            with col1:
                st.image(photo[7], use_column_width=True)
            with col2:
                if photo[2]:
                    st.write(photo[2])
                if photo[4]:
                    st.caption(f"📍 {photo[4]}")
                people_ids = json.loads(photo[8] or "[]")
                people_names = [family_members.get(pid, "Unknown") for pid in people_ids]
                if people_names:
                    st.caption("👥 " + ", ".join(people_names))
                tags = json.loads(photo[9] or "[]")
                if tags:
                    st.caption("🏷️ " + ", ".join(tags))

elif view == "Grid":
    if photos:
        cols = st.columns(5)
        for i, photo in enumerate(photos):
            with cols[i % 5]:
                if st.button("👀 View", key=f"view_{photo[0]}"):
                    st.session_state.view_photo = photo[0]
                st.image(photo[7], use_column_width=True)
                st.caption(f"{photo[1][:20]}{'...' if len(photo[1])>20 else ''}\n{photo[3] or 'No date'}")

# Photo detail modal-style
if "view_photo" in st.session_state:
    pid = st.session_state.view_photo
    c.execute("""SELECT p.*, u.name, u.role FROM photos p JOIN users u ON p.uploader_id=u.id WHERE p.id=?""", (pid,))
    detail = c.fetchone()
    if detail:
        st.markdown(f"### {detail[1]}")
        st.image(detail[7], use_column_width=True)
        col1, col2 = st.columns(2)
        with col1:
            if detail[2]:
                st.write(detail[2])
            if detail[4]:
                st.caption(f"📍 {detail[4]}")
        with col2:
            st.caption(f"📅 {detail[3]}")
            st.caption(f"Uploaded by {detail[11]} ({detail[12]})")
            people_ids = json.loads(detail[8] or "[]")
            people_names = [family_members.get(pid, "Unknown") for pid in people_ids]
            if people_names:
                st.caption("👥 " + ", ".join(people_names))
            tags = json.loads(detail[9] or "[]")
            if tags:
                st.caption("🏷️ " + ", ".join(tags))
        if st.button("✖ Close"):
            del st.session_state.view_photo
            st.rerun()

st.caption("Tanielu Family Story Archive © 2025 – Private & Shared Forever")