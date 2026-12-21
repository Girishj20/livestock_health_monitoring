import importlib
import os
import pytest
from datetime import date

import config
import app as app_module
from app import create_app
from app.extensions import db_session, get_engine
from app.models.user import User
from app.models.farm import Farm, FarmMembership
from app.models.animal import Animal
from app.models.health_observation import HealthObservation
from app.models.vaccination import Vaccination
from app.models.reference import DiseaseReference, ModelRegistry
from app.utils.auto_seeder import ensure_initial_seed


def test_auto_seeder_populates_all_tables_cleanly(client):
    """ensure_initial_seed must succeed without errors using real model field names."""
    ensure_initial_seed()

    assert db_session.query(User).count() == 3
    assert db_session.query(DiseaseReference).count() >= 4
    assert db_session.query(ModelRegistry).count() >= 5
    assert db_session.query(Farm).count() == 1
    assert db_session.query(FarmMembership).count() == 2
    assert db_session.query(Animal).count() == 5
    assert db_session.query(HealthObservation).count() == 1
    assert db_session.query(Vaccination).count() == 1

    # Running a second time must be idempotent
    ensure_initial_seed()
    assert db_session.query(User).count() == 3
    assert db_session.query(Farm).count() == 1
    assert db_session.query(Animal).count() == 5


def test_data_persists_across_logout_and_restart(tmp_path, monkeypatch):
    """Saved user, farm, animal, observation, and vaccination must survive logout and app restart."""
    db_file = tmp_path / "persist_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SEED_SAMPLE_DATA", "0")
    monkeypatch.delenv("VERCEL", raising=False)
    importlib.reload(config)
    importlib.reload(app_module)

    # First app instance: register, login, save farm/animal/observation/vaccination, logout
    app1 = app_module.create_app("development")
    app1.config["WTF_CSRF_ENABLED"] = False
    c1 = app1.test_client()

    r = c1.post("/register", data={
        "full_name": "Persistence Farmer",
        "email": "persist@farm.test",
        "password": "Password123",
        "confirm_password": "Password123",
        "role": "farmer",
        "phone": "9999999999",
        "farm_name": "Sunrise Dairy",
        "farm_location": "Pune"
    }, follow_redirects=True)
    assert r.status_code == 200

    r = c1.post("/login", data={
        "email": "persist@farm.test",
        "password": "Password123"
    }, follow_redirects=True)
    assert r.status_code == 200

    with app1.app_context():
        user = db_session.query(User).filter_by(email="persist@farm.test").one()
        farm = db_session.query(Farm).filter_by(owner_id=user.id).one()
        farm_id = farm.id

    r = c1.post("/animals/register", data={
        "farm_id": str(farm_id),
        "animal_tag": "COW-P-01",
        "animal_name": "Kaveri",
        "species": "Cow",
        "breed": "Gir",
        "sex": "Female",
        "weight_kg": "450",
        "production_purpose": "Dairy"
    }, follow_redirects=True)
    assert r.status_code == 200

    with app1.app_context():
        animal = db_session.query(Animal).filter_by(animal_tag="COW-P-01").one()
        animal_id = animal.id

    r = c1.post("/observations/record", data={
        "animal_id": str(animal_id),
        "temperature_c": "38.7",
        "heart_rate_bpm": "62",
        "respiratory_rate_bpm": "22",
        "food_intake": "Normal",
        "additional_notes": "Healthy check before logout"
    }, follow_redirects=True)
    assert r.status_code == 200

    r = c1.post("/vaccinations/record", data={
        "animal_id": str(animal_id),
        "vaccine_name": "FMD Booster",
        "vaccination_date": date.today().isoformat(),
        "status": "Completed"
    }, follow_redirects=True)
    assert r.status_code == 200

    # Logout and simulate full server restart (dispose engine & drop scoped session)
    r = c1.get("/logout", follow_redirects=True)
    assert r.status_code == 200

    with app1.app_context():
        db_session.remove()
        get_engine().dispose()

    # Second fresh app instance connected to the same database file
    app2 = app_module.create_app("development")
    app2.config["WTF_CSRF_ENABLED"] = False
    c2 = app2.test_client()

    r = c2.post("/login", data={
        "email": "persist@farm.test",
        "password": "Password123"
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b"COW-P-01" in c2.get("/animals").data
    assert b"Sunrise Dairy" in c2.get("/farms").data

    with app2.app_context():
        user = db_session.query(User).filter_by(email="persist@farm.test").one()
        assert db_session.query(Farm).filter_by(owner_id=user.id).count() == 1
        animal = db_session.query(Animal).filter_by(animal_tag="COW-P-01").one()
        assert db_session.query(HealthObservation).filter_by(animal_id=animal.id).count() == 1
        assert db_session.query(Vaccination).filter_by(animal_id=animal.id).count() == 1
        db_session.remove()
        get_engine().dispose()

    # Restore default config module state
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SEED_SAMPLE_DATA", raising=False)
    importlib.reload(config)
    importlib.reload(app_module)


def test_config_detects_ephemeral_and_normalizes_postgres_url(monkeypatch):
    """Config should flag Vercel SQLite as ephemeral and normalize postgres:// URLs."""
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PRISMA_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL_NON_POOLING", raising=False)
    importlib.reload(config)
    assert config.BaseConfig.IS_EPHEMERAL_DB is True

    monkeypatch.setenv("POSTGRES_URL", "postgres://user:pass@db.example.com:5432/livestock")
    importlib.reload(config)
    assert config.BaseConfig.SQLALCHEMY_DATABASE_URI == "postgresql+psycopg://user:pass@db.example.com:5432/livestock"
    assert config.BaseConfig.IS_EPHEMERAL_DB is False

    # Restore clean config module state
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    importlib.reload(config)
