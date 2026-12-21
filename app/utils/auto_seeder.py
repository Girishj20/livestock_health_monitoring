import json
import logging
from datetime import datetime, date, timedelta
from app.extensions import db_session
from app.models.user import User
from app.models.reference import DiseaseReference, ModelRegistry
from app.models.farm import Farm, FarmMembership
from app.models.animal import Animal
from app.models.health_observation import HealthObservation
from app.models.vaccination import Vaccination

logger = logging.getLogger(__name__)


def ensure_initial_seed():
    """Ensure database has reference diseases, ML registry, and demo accounts/animals.

    Uses atomic transactions and exact SQLAlchemy model field names so seeding
    never partially commits or fails silently.
    """
    # 1. Seed Disease References independently if empty
    try:
        if db_session.query(DiseaseReference).count() == 0:
            diseases = [
                {
                    'disease_name': 'Mastitis',
                    'applicable_species': 'Cow, Buffalo, Goat, Sheep',
                    'category': 'Bacterial',
                    'description': 'Inflammation of the mammary gland and udder tissue, predominantly bacterial.',
                    'warning_signs': 'Swollen, warm, hard, or tender udder quarters; abnormal milk; elevated body temperature.',
                    'prevention_information': 'Strict milking parlor hygiene; teat dip disinfectants; clean bedding.',
                    'biosecurity_considerations': 'Milk infected cows last; isolate chronic carriers.',
                    'when_to_call_vet': 'When fever exceeds 40°C, animal becomes recumbent, or quarter turns gangrenous.',
                    'veterinary_reference': 'Merck Veterinary Manual - Mastitis in Large Animals',
                    'reviewed_at': date(2026, 1, 15)
                },
                {
                    'disease_name': 'Foot and Mouth Disease (FMD)',
                    'applicable_species': 'Cow, Buffalo, Goat, Sheep',
                    'category': 'Viral',
                    'description': 'Highly contagious viral disease affecting cloven-hoofed domestic animals.',
                    'warning_signs': 'High fever (40-41°C); vesicles/blisters on tongue, gums, feet; ropy salivation; lameness.',
                    'prevention_information': 'Routine prophylactic vaccination every 6 months; animal movement control.',
                    'biosecurity_considerations': 'Strict boundary disinfection; 4% sodium carbonate footbaths.',
                    'when_to_call_vet': 'REPORT IMMEDIATELY: Notifiable transboundary animal disease.',
                    'veterinary_reference': 'WOAH Terrestrial Manual - FMD Guidelines',
                    'reviewed_at': date(2026, 2, 10)
                },
                {
                    'disease_name': 'Lumpy Skin Disease (LSD)',
                    'applicable_species': 'Cow, Buffalo',
                    'category': 'Viral',
                    'description': 'Vector-borne poxviral condition with nodular cutaneous lesions.',
                    'warning_signs': 'Firm skin nodules (2-5 cm) over neck, limbs, udder; fever (>40°C); enlarged lymph nodes.',
                    'prevention_information': 'Annual live-attenuated homologous LSD or goat pox vaccine; vector control.',
                    'biosecurity_considerations': 'Vector netting; quarantine new animals.',
                    'when_to_call_vet': 'Immediate reporting upon observing generalized nodular eruptions.',
                    'veterinary_reference': 'FAO Manual on Lumpy Skin Disease for Veterinarians',
                    'reviewed_at': date(2026, 1, 20)
                },
                {
                    'disease_name': 'Bovine Brucellosis',
                    'applicable_species': 'Cow, Buffalo',
                    'category': 'Bacterial',
                    'description': 'Chronic infectious bacterial disease causing abortion in late pregnancy.',
                    'warning_signs': 'Late gestation abortion (7-8 months); retained placenta; severe metritis.',
                    'prevention_information': 'Vaccinate female calves (4-8 months) with Brucella abortus Strain 19; test and segregate.',
                    'biosecurity_considerations': 'ZOONOTIC: Causes undulant fever in humans. Always wear gloves.',
                    'when_to_call_vet': 'Any abortion storm in dairy herds requires immediate serological testing.',
                    'veterinary_reference': 'CDC / WHO Guidelines for Brucellosis Prevention',
                    'reviewed_at': date(2026, 1, 5)
                }
            ]
            for d in diseases:
                db_session.add(DiseaseReference(**d))
            db_session.commit()
    except Exception:
        logger.exception("Failed seeding DiseaseReference records")
        db_session.rollback()

    # 2. Seed Model Registry independently if empty
    try:
        if db_session.query(ModelRegistry).count() == 0:
            models = [
                {'model_name': 'Multi-Species Disease Risk Classifier', 'species': 'Multi-Species', 'model_version': '1.0.0', 'model_path': 'models/livestock_disease_model.joblib', 'feature_schema': '{"numerical": 16, "categorical": 5}', 'training_dataset_reference': 'datasets/sample/livestock_disease_dataset.csv', 'evaluation_metrics': '{"accuracy": 1.0}', 'status': 'Active'},
                {'model_name': 'Bovine (Cow) Specialized Risk Classifier', 'species': 'Cow', 'model_version': 'cow_v1.0.0', 'model_path': 'models/cow_disease_model.joblib', 'feature_schema': '{"numerical": 16, "categorical": 5}', 'training_dataset_reference': 'datasets/sample/livestock_disease_dataset.csv', 'evaluation_metrics': '{"accuracy": 1.0}', 'status': 'Active'},
                {'model_name': 'Buffalo Specialized Risk Classifier', 'species': 'Buffalo', 'model_version': 'buffalo_v1.0.0', 'model_path': 'models/buffalo_disease_model.joblib', 'feature_schema': '{"numerical": 16, "categorical": 5}', 'training_dataset_reference': 'datasets/sample/livestock_disease_dataset.csv', 'evaluation_metrics': '{"accuracy": 1.0}', 'status': 'Active'},
                {'model_name': 'Caprine (Goat) Specialized Risk Classifier', 'species': 'Goat', 'model_version': 'goat_v1.0.0', 'model_path': 'models/goat_disease_model.joblib', 'feature_schema': '{"numerical": 16, "categorical": 5}', 'training_dataset_reference': 'datasets/sample/livestock_disease_dataset.csv', 'evaluation_metrics': '{"accuracy": 1.0}', 'status': 'Active'},
                {'model_name': 'Ovine (Sheep) Specialized Risk Classifier', 'species': 'Sheep', 'model_version': 'sheep_v1.0.0', 'model_path': 'models/sheep_disease_model.joblib', 'feature_schema': '{"numerical": 16, "categorical": 5}', 'training_dataset_reference': 'datasets/sample/livestock_disease_dataset.csv', 'evaluation_metrics': '{"accuracy": 1.0}', 'status': 'Active'}
            ]
            for m in models:
                db_session.add(ModelRegistry(**m))
            db_session.commit()
    except Exception:
        logger.exception("Failed seeding ModelRegistry records")
        db_session.rollback()

    # 3. Seed Demo Users, Farm, Animals, Observation, and Vaccination atomically
    try:
        if db_session.query(User).count() > 0:
            return

        admin = User(
            full_name="System Administrator",
            email="admin@livestock.org",
            role="administrator",
            phone="+91 98765 43210",
            account_status="active"
        )
        admin.set_password("Admin@123")
        db_session.add(admin)

        farmer = User(
            full_name="Ramesh Kumar (Farmer)",
            email="farmer@greenpastures.com",
            role="farmer",
            phone="+91 98111 22334",
            account_status="active"
        )
        farmer.set_password("Farmer@123")
        db_session.add(farmer)

        vet = User(
            full_name="Dr. Anjali Sharma (Veterinarian)",
            email="vet@animalcare.org",
            role="veterinarian",
            phone="+91 98222 33445",
            account_status="active"
        )
        vet.set_password("Doctor@123")
        db_session.add(vet)
        db_session.flush()

        farm = Farm(
            farm_name="Green Pastures Dairy",
            owner_id=farmer.id,
            location="Karnal District, Haryana",
            farm_type="Dairy",
            status="active"
        )
        db_session.add(farm)
        db_session.flush()

        db_session.add(FarmMembership(farm_id=farm.id, user_id=farmer.id, permission_level="admin"))
        db_session.add(FarmMembership(farm_id=farm.id, user_id=vet.id, permission_level="edit"))

        animals_data = [
            {'animal_tag': 'COW-GIR-0101', 'animal_name': 'Gauri', 'species': 'Cow', 'breed': 'Gir', 'sex': 'Female', 'date_of_birth': date(2021, 5, 12), 'weight_kg': 465.0, 'production_purpose': 'Dairy', 'status': 'Active', 'health_status': 'Normal'},
            {'animal_tag': 'COW-HF-0102', 'animal_name': 'Lakshmi', 'species': 'Cow', 'breed': 'Holstein Friesian', 'sex': 'Female', 'date_of_birth': date(2022, 2, 18), 'weight_kg': 580.0, 'production_purpose': 'Dairy', 'status': 'Active', 'health_status': 'Attention Required'},
            {'animal_tag': 'BUF-MUR-0201', 'animal_name': 'Shyamali', 'species': 'Buffalo', 'breed': 'Murrah', 'sex': 'Female', 'date_of_birth': date(2020, 8, 25), 'weight_kg': 610.0, 'production_purpose': 'Dairy', 'status': 'Active', 'health_status': 'Monitoring Required'},
            {'animal_tag': 'GOT-JAM-0301', 'animal_name': 'Raja', 'species': 'Goat', 'breed': 'Jamnapari', 'sex': 'Male', 'date_of_birth': date(2023, 1, 10), 'weight_kg': 68.0, 'production_purpose': 'Breeding', 'status': 'Active', 'health_status': 'Normal'},
            {'animal_tag': 'SHP-MER-0401', 'animal_name': 'Nandi', 'species': 'Sheep', 'breed': 'Merino', 'sex': 'Female', 'date_of_birth': date(2023, 4, 15), 'weight_kg': 52.0, 'production_purpose': 'Wool', 'status': 'Active', 'health_status': 'Normal'}
        ]

        created_animals = []
        for ad in animals_data:
            animal = Animal(farm_id=farm.id, owner_id=farmer.id, **ad)
            db_session.add(animal)
            created_animals.append(animal)
        db_session.flush()

        obs1 = HealthObservation(
            animal_id=created_animals[0].id,
            recorded_by=farmer.id,
            observed_at=datetime.utcnow() - timedelta(hours=3),
            temperature_c=38.6,
            heart_rate_bpm=64.0,
            respiratory_rate_bpm=22.0,
            weight_kg=465.0,
            food_intake='Normal',
            water_intake='Normal',
            walking_activity='Normal',
            grazing_activity='Normal',
            rumination='Normal',
            resting_behavior='Normal',
            body_condition_score=3.5,
            symptoms=json.dumps([]),
            additional_notes='Animal alert, active, eating well and ruminating regularly.',
            data_source='manual'
        )
        db_session.add(obs1)

        vac1 = Vaccination(
            animal_id=created_animals[0].id,
            vaccine_name='FMD Quadrivalent Oil Adjuvant',
            vaccination_date=date(2025, 11, 15),
            next_due_date=date(2026, 5, 15),
            administered_by=vet.full_name,
            batch_reference='FMD-2025-BATCH09',
            status='Completed',
            notes='Routine prophylactic vaccination.'
        )
        db_session.add(vac1)

        db_session.commit()
    except Exception:
        logger.exception("Failed seeding initial demo accounts and farm data")
        db_session.rollback()
        raise
