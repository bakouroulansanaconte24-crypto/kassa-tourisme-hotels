import os
from datetime import datetime, date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from io import BytesIO

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "CHANGE-ME-BEFORE-DEPLOYMENT")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///kassa.db").replace("postgres://", "postgresql://")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    hotel_id = db.Column(db.Integer, db.ForeignKey("hotel.id"))
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Hotel(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(150), default="Îles de Kassa")
    username = db.Column(db.String(80), unique=True, nullable=False)

class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    hotel_id = db.Column(db.Integer, db.ForeignKey("hotel.id"), nullable=False)
    customer_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    email = db.Column(db.String(150))
    visitor_type = db.Column(db.String(30), nullable=False)
    arrival_date = db.Column(db.Date, nullable=False)
    days = db.Column(db.Integer, default=1)
    payment_reference = db.Column(db.String(100))
    reference = db.Column(db.String(30), unique=True, nullable=False)
    status = db.Column(db.String(20), default="active")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cancellation_reason = db.Column(db.Text)
    cancelled_at = db.Column(db.DateTime)

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session: return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            user = db.session.get(User, session["user_id"])
            if not user or user.role not in allowed: abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and user.check_password(request.form.get("password", "")):
            session.clear()
            session["user_id"] = user.id
            return redirect(url_for("dashboard"))
        flash("Identifiant ou mot de passe incorrect.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = db.session.get(User, session["user_id"])
    q = Reservation.query
    if user.role == "hotel": q = q.filter_by(hotel_id=user.hotel_id)
    reservations = q.order_by(Reservation.created_at.desc()).all()
    hotels = Hotel.query.count() if user.role != "hotel" else 1
    return render_template("dashboard.html", user=user, reservations=reservations, hotels=hotels,
                           active=sum(r.status == "active" for r in reservations),
                           cancelled=sum(r.status == "cancelled" for r in reservations))

@app.route("/hotels", methods=["GET", "POST"])
@roles("admin")
def hotels():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not name or not username or len(password) < 10:
            flash("Renseigne le nom, l'identifiant et un mot de passe d'au moins 10 caractères.")
        elif User.query.filter_by(username=username).first():
            flash("Cet identifiant existe déjà.")
        else:
            h = Hotel(name=name, location=request.form.get("location", "Îles de Kassa"), username=username)
            db.session.add(h); db.session.flush()
            u = User(username=username, role="hotel", hotel_id=h.id); u.set_password(password)
            db.session.add(u); db.session.commit()
            flash("Hôtel et compte hôtelier créés.")
            return redirect(url_for("hotels"))
    return render_template("hotels.html", hotels=Hotel.query.all())

@app.route("/users", methods=["GET", "POST"])
@roles("admin")
def users():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        if role not in ("mayor", "director") or len(password) < 10 or not username:
            flash("Compte institutionnel invalide. Mot de passe : 10 caractères minimum.")
        elif User.query.filter_by(username=username).first():
            flash("Cet identifiant existe déjà.")
        else:
            u = User(username=username, role=role); u.set_password(password)
            db.session.add(u); db.session.commit(); flash("Compte créé.")
            return redirect(url_for("users"))
    return render_template("users.html", users=User.query.filter(User.role.in_(["mayor","director"])).all())

@app.route("/reservations", methods=["GET", "POST"])
@roles("admin", "hotel")
def reservations():
    user = db.session.get(User, session["user_id"])
    if request.method == "POST":
        hotel_id = user.hotel_id if user.role == "hotel" else request.form.get("hotel_id", type=int)
        if not hotel_id or not Hotel.query.get(hotel_id):
            flash("Choisis un hôtel valide.")
        else:
            try: arrival = date.fromisoformat(request.form.get("arrival_date"))
            except Exception: arrival = None
            if not arrival:
                flash("Date d'arrivée invalide.")
            else:
                import secrets
                r = Reservation(hotel_id=hotel_id, customer_name=request.form.get("customer_name","").strip(),
                    phone=request.form.get("phone","").strip(), email=request.form.get("email","").strip(),
                    visitor_type=request.form.get("visitor_type","resident"), arrival_date=arrival,
                    days=max(1, request.form.get("days", 1, type=int)),
                    payment_reference=request.form.get("payment_reference","").strip(),
                    reference="KTH-" + secrets.token_hex(5).upper())
                db.session.add(r); db.session.commit()
                return redirect(url_for("document", reservation_id=r.id, kind="recu"))
    q = Reservation.query
    if user.role == "hotel": q = q.filter_by(hotel_id=user.hotel_id)
    return render_template("reservations.html", reservations=q.order_by(Reservation.created_at.desc()).all(),
                           hotels=Hotel.query.all(), user=user)

@app.route("/cancel/<int:reservation_id>", methods=["POST"])
@roles("admin", "hotel")
def cancel(reservation_id):
    user = db.session.get(User, session["user_id"])
    r = db.session.get(Reservation, reservation_id) or abort(404)
    if user.role == "hotel" and r.hotel_id != user.hotel_id: abort(403)
    reason = request.form.get("reason", "").strip()
    if not reason: flash("Le motif d'annulation est obligatoire.")
    elif r.status == "active":
        r.status = "cancelled"; r.cancellation_reason = reason; r.cancelled_at = datetime.utcnow()
        db.session.commit(); flash("Réservation annulée et conservée dans l'historique.")
    return redirect(url_for("reservations"))

@app.route("/document/<int:reservation_id>/<kind>")
@login_required
def document(reservation_id, kind):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    user = db.session.get(User, session["user_id"])
    r = db.session.get(Reservation, reservation_id) or abort(404)
    if user.role == "hotel" and r.hotel_id != user.hotel_id: abort(403)
    if kind not in ("recu", "carte", "ticket"): abort(404)
    hotel = db.session.get(Hotel, r.hotel_id)
    buf = BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 18); c.drawString(55, 790, "KASSA TOURISME & HOTELS")
    c.setFont("Helvetica-Bold", 14); c.drawString(55, 750, kind.upper() + " D'ACCES")
    c.setFont("Helvetica", 11)
    lines = [f"Hôtel : {hotel.name}", f"Client : {r.customer_name}", f"Téléphone : {r.phone}",
             f"Type : {r.visitor_type}", f"Arrivée : {r.arrival_date}", f"Durée : {r.days} jour(s)",
             f"Référence : {r.reference}", f"Statut : {r.status}"]
    y = 710
    for line in lines: c.drawString(55, y, line); y -= 25
    c.drawString(55, y-15, "Document de démonstration - validation à l'entrée à mettre en place.")
    c.save(); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"{kind}_{r.reference}.pdf", mimetype="application/pdf")

@app.route("/setup")
def setup():
    if os.environ.get("ALLOW_SETUP", "false").lower() != "true": abort(404)
    db.create_all()
    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD", "")
    if len(password) < 12: return "Configure ADMIN_PASSWORD (12 caractères minimum) puis recharge cette page.", 400
    if not User.query.filter_by(username=username).first():
        u = User(username=username, role="admin"); u.set_password(password); db.session.add(u); db.session.commit()
    return "Initialisation terminée. Désactive ALLOW_SETUP après cette étape."

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
