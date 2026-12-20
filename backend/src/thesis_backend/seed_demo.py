"""Load the English-language recruitment demo into the configured local stack."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

import pymupdf
from sqlalchemy import select

from thesis_backend.database.session import SessionLocal
from thesis_backend.models import CVDocument, Candidate, DispositionReason, Job
from thesis_backend.schemas.domain import ApplicationCreate, JobCreate, JobRequirementCreate
from thesis_backend.schemas.extraction import CvProfile
from thesis_backend.services import applications, candidates, extraction, jobs


@dataclass(frozen=True)
class Opening:
    title: str
    department: str
    location: str
    brief: str
    skills: tuple[str, str, str]
    names: tuple[str, ...]


OPENINGS = (
    Opening(
        "Platform Engineer", "Engineering", "Austin, TX",
        "Build reliable deployment workflows and self-service infrastructure for our product teams.",
        ("Python", "Kubernetes", "Terraform"),
        ("Charlotte Reed", "Ethan Brooks", "Maya Thompson", "Noah Bennett", "Olivia Carter",
         "Liam Parker", "James Mitchell", "Amelia Morgan"),
    ),
    Opening(
        "Product Designer", "Product & Design", "London, UK",
        "Translate customer research into accessible prototypes and reusable design system components.",
        ("Figma", "User research", "Accessibility"),
        ("Sophie Walker", "Oliver Hughes", "Isabella Clark", "George Wilson", "Emily Turner",
         "Henry Cooper", "Grace Evans", "Lucas Scott"),
    ),
    Opening(
        "Customer Success Manager", "Customer Experience", "Toronto, ON",
        "Guide software customers through onboarding, adoption reviews, and renewal planning.",
        ("Customer onboarding", "Account planning", "HubSpot"),
        ("Ava Sullivan", "Benjamin Foster", "Zoe Adams", "Daniel Green", "Hannah Taylor",
         "Jack Murphy", "Chloe Wright", "Andrew Baker"),
    ),
    Opening(
        "Data Analyst", "Analytics", "Seattle, WA",
        "Help product and operations teams define metrics, validate data, and answer business questions.",
        ("SQL", "Tableau", "Experiment analysis"),
        ("Natalie Hill", "Leo Collins", "Ella Richardson", "Samuel Price", "Lucy Hayes",
         "Theo Martin", "Scarlett Wood", "Felix Dawson"),
    ),
)
MARKER = "Fictional recruitment demo."
CV_POSITIONS = {0, 1, 2, 3, 4, 6}


def person_profile(opening: Opening, index: int, name: str, email: str) -> CvProfile:
    company = ("Brightfield Studio", "Harborline Software", "Cedarpoint Systems", "Maplebridge Labs")[index % 4]
    return CvProfile.model_validate({
        "personal_information": {"full_name": name, "emails": [email], "location": opening.location},
        "summary": f"{opening.title} with hands-on experience in {opening.skills[0]} and {opening.skills[1]}.",
        "skills": [{"raw_name": name} for name in opening.skills],
        "work_experience": [{
            "job_title": opening.title, "company": company,
            "start_date": f"{2018 + (index % 6)}-09", "is_current": True,
            "description": [
                f"Delivered projects using {opening.skills[0]} and {opening.skills[1]}.",
                "Shared progress in English and documented decisions for distributed teammates.",
            ],
        }],
        "education": [{"degree": "Bachelor's degree", "field_of_study": opening.department}],
        "languages": [{"name": "English", "proficiency": "Native" if index % 3 == 0 else "Fluent"}],
    })


def create_opening(db, opening: Opening, *, draft: bool = False) -> Job:
    title = "[Demo] " + opening.title
    current = db.scalar(select(Job).where(Job.title == title, Job.description.contains(MARKER)))
    if current is not None:
        return current
    job = jobs.create_job(db, JobCreate(
        title=title, department=opening.department, location=opening.location, employment_type="full_time",
        description=opening.brief + "\n\n" + MARKER,
        requirements=[
            JobRequirementCreate(category="skill", label=skill, required=index < 2)
            for index, skill in enumerate(opening.skills)
        ] + [JobRequirementCreate(category="language", label="Professional English", required=True)],
    ))
    if not draft:
        jobs.change_status(job, "open")
    return job


def create_pdf(path: Path, profile: CvProfile) -> None:
    personal = profile.personal_information
    experience = profile.work_experience[0]
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        blue = (0.12, 0.22, 0.38)
        page.insert_text((48, 72), personal.full_name, fontsize=28, color=blue)
        page.insert_text((48, 100), experience.job_title, fontsize=14)
        page.insert_text((48, 126), f"{personal.location}  |  {personal.emails[0]}", fontsize=10)
        sections = (
            ("Summary", profile.summary),
            ("Experience", f"{experience.job_title} · {experience.company}\n" + "\n".join(experience.description)),
            ("Skills", " · ".join(skill.raw_name for skill in profile.skills)),
            ("Languages", f"English ({profile.languages[0].proficiency})"),
        )
        for y, (heading, content) in zip((172, 263, 402, 489), sections):
            page.insert_text((48, y), heading, fontsize=13, color=blue)
            page.insert_textbox(pymupdf.Rect(48, y + 12, 547, y + 88), content, fontsize=11)
        page.insert_text((48, 770), MARKER, fontsize=9)
        pdf.save(path)


def prepare_records():
    cohorts = []
    with SessionLocal.begin() as db:
        for opening in OPENINGS:
            job = create_opening(db, opening)
            people = []
            for index, name in enumerate(opening.names):
                email = "demo." + name.lower().replace(" ", ".") + "@example.test"
                profile = person_profile(opening, index, name, email)
                person = db.scalar(select(Candidate).where(Candidate.primary_email == email))
                if person is None:
                    person = candidates.create_candidate(db, profile, source="manual")
                people.append((person.id, person.archived_at is not None, profile))
            cohorts.append((job.id, people))
        create_opening(db, Opening(
            "Technical Writer", "Engineering", "Remote, UK",
            "Create approachable API guides and maintain documentation for software releases.",
            ("Technical writing", "API documentation", "Editing"), (),
        ), draft=True)
    return cohorts


def prepare_documents(cohorts):
    documents = {}
    with TemporaryDirectory(prefix="cv-management-demo-") as folder:
        for _, people in cohorts:
            for index, (person_id, archived, profile) in enumerate(people):
                if archived or index not in CV_POSITIONS:
                    continue
                name = profile.personal_information.full_name
                email = profile.personal_information.emails[0]
                ident = uuid5(NAMESPACE_URL, "https://example.test/cv-management-demo/" + email).hex
                with SessionLocal() as db:
                    existing = db.get(CVDocument, ident)
                    if existing:
                        if existing.candidate_id != person_id:
                            raise RuntimeError("A demo CV ID is already linked to a different candidate.")
                        documents[person_id] = ident
                        continue
                source = Path(folder) / (name.replace(" ", "_") + "_CV.pdf")
                create_pdf(source, profile)
                extraction.store_upload(
                    ident, source.name, f"demo/{ident}/original.pdf", "application/pdf",
                    source.stat().st_size, source, person_id,
                    profile=profile.model_dump(mode="json"),
                )
                documents[person_id] = ident
    return documents


def prepare_applications(cohorts, documents):
    created = 0
    with SessionLocal.begin() as db:
        reason = db.scalar(select(DispositionReason).where(
            DispositionReason.active.is_(True), DispositionReason.outcome == "rejected",
        ).order_by(DispositionReason.name).limit(1))
        for group, (job_id, people) in enumerate(cohorts):
            job = jobs.require_job(db, job_id)
            if job.status != "open":
                continue
            stages = jobs.active_stages(job)
            for index, (person_id, archived, _) in enumerate(people[:-1]):
                if archived or applications.existing_application_id(db, person_id, job_id):
                    continue
                item = applications.create_application(db, ApplicationCreate(
                    job_id=job_id, candidate_id=person_id, cv_document_id=documents.get(person_id),
                    source=("Careers site", "Employee referral", "Talent pool")[index % 3],
                ))
                position = (0, 0, 1, 2, 3, 4, 4)[index]
                stage = stages[min(position, len(stages) - 1)]
                if position:
                    applications.change_stage(db, item, stage.id)
                if index == 6 and stage.kind == "offer":
                    if group % 2 == 0:
                        applications.complete_application(db, item, "hired", "Accepted the offer.")
                    elif reason is not None:
                        applications.complete_application(db, item, "rejected", "The team continued with another candidate.", reason.id)
                created += 1
    return created


def main() -> None:
    cohorts = prepare_records()
    documents = prepare_documents(cohorts)
    created = prepare_applications(cohorts, documents)
    print(f"Demo workspace: {len(cohorts) + 1} job records, {sum(len(people) for _, people in cohorts)} candidate records, "
          f"{len(documents)} CVs, {created} newly created applications.")


if __name__ == "__main__":
    main()
