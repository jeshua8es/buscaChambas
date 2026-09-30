"""Catálogo de bolsas de empleo y plataformas freelance disponibles para consulta."""
from dataclasses import dataclass

from platform_discovery import discovered_platforms


@dataclass(frozen=True)
class Platform:
    name: str
    url: str
    category: str
    integrated: bool = False
    south_america_rank: int = 99
    manual_latam: bool = False


SOUTH_AMERICA_PRIORITY = {
    "Workana": 1,
    "Torre": 2,
    "Upwork": 3,
    "Freelancer": 4,
    "Toptal": 5,
    "LinkedIn": 6,
    "Andela": 7,
    "Wellfound": 8,
    "Hubstaff Talent": 9,
    "Remote OK": 10,
    "We Work Remotely": 11,
    "Remotive": 12,
    "Himalayas": 13,
    "Jobicy": 14,
    "Arc": 15,
    "Remote.co": 16,
    "Working Nomads": 17,
    "Fiverr": 18,
    "PeoplePerHour": 19,
    "Contra": 20,
    "TECLA": 21,
    "Jobright": 22,
    "Careerjet": 23,
    "AI Dev Jobs": 24,
}

def _platforms(
    category: str,
    entries: list[tuple[str, str]],
    integrated: set[str] | None = None,
    manual_latam: set[str] | None = None,
) -> list[Platform]:
    integrated = integrated or set()
    manual_latam = manual_latam or set()
    platforms = [
        Platform(
            name,
            url,
            category,
            name in integrated,
            SOUTH_AMERICA_PRIORITY.get(name, 99),
            name in manual_latam,
        )
        for name, url in entries
    ]
    return sorted(platforms, key=lambda platform: platform.south_america_rank)


EMPLOYMENT_PLATFORMS = _platforms(
    "Empleo remoto",
    [
        ("Toptal", "https://www.toptal.com"),
        ("SkipTheDrive", "https://www.skipthedrive.com"),
        ("NoDesk", "https://nodesk.co"),
        ("RemoteHabits", "https://remotehabits.com"),
        ("Remote4Me", "https://remote4me.com"),
        ("Pangian", "https://pangian.com"),
        ("Remotees", "https://remotees.com"),
        ("JustRemote", "https://justremote.co"),
        ("RemoteCrew", "https://remotecrew.io"),
        ("Europe Remotely", "https://europeremotely.com"),
        ("FlexJobs", "https://www.flexjobs.com"),
        ("Remote.co", "https://remote.co"),
        ("We Work Remotely", "https://weworkremotely.com"),
        ("Remote OK", "https://remoteok.com"),
        ("Wellfound", "https://wellfound.com"),
        ("LinkedIn", "https://www.linkedin.com"),
        ("GitHub Careers", "https://careers.github.com"),
        ("Indeed", "https://www.indeed.com"),
        ("Working Nomads", "https://www.workingnomads.com"),
        ("SimplyHired", "https://www.simplyhired.com"),
        ("Jobspresso", "https://jobspresso.co"),
        ("Virtual Vocations", "https://www.virtualvocations.com"),
        ("Outsourcely", "https://www.outsourcely.com"),
        ("Hubstaff Talent", "https://talent.hubstaff.com"),
        ("Himalayas", "https://himalayas.app"),
        ("Monster", "https://www.monster.com"),
        ("NexRep", "https://nexrep.com"),
        ("Arc", "https://arc.dev"),
        ("Crossover", "https://www.crossover.com"),
        ("Dynamite Jobs", "https://dynamitejobs.com"),
        ("Y Combinator Jobs", "https://www.ycombinator.com/jobs"),
        ("Startup Jobs", "https://startup.jobs"),
        ("AI Jobs", "https://aijobs.net"),
        ("Crypto Jobs List", "https://cryptojobslist.com"),
        ("Web3 Career", "https://web3.career"),
        ("Authentic Jobs", "https://authenticjobs.com"),
        ("DailyRemote", "https://dailyremote.com"),
        ("RemoteLeaf", "https://remoteleaf.com"),
        ("PowerToFly", "https://powertofly.com"),
        ("Working Not Working", "https://workingnotworking.com"),
        ("Peerlist Jobs", "https://peerlist.io/jobs"),
        ("Torre", "https://torre.ai"),
        ("TECLA", "https://app.tecla.io/jobs"),
        ("Jobright", "https://jobright.ai/jobs"),
        ("Careerjet", "https://www.careerjet.com"),
        ("AI Dev Jobs", "https://aidevboard.com"),
        ("Hiring LATAM", "https://hiring.lat"),
        ("Findjobit", "https://findjobit.com/jobs"),
        ("RemoteJobs.lat", "https://remotejobs.lat"),
        ("JobsCollider", "https://jobscollider.com/remote-jobs"),
        ("Real Work From Anywhere", "https://www.realworkfromanywhere.com"),
        ("Remote Backend Jobs", "https://www.remotebackendjobs.com"),
        ("Remote Frontend Jobs", "https://www.remotefrontendjobs.com"),
        ("Andela", "https://andela.com"),
                ("Workew", "https://workew.com"),
        ("Jobicy", "https://jobicy.com"),
        ("Arbeitnow", "https://arbeitnow.com"),
        ("GetOnBoard", "https://www.getonbrd.com"),
        ("Remotive", "https://remotive.com"),
        ("Greenhouse", "https://boards.greenhouse.io"),
        ("Lever", "https://jobs.lever.co"),
        ("Ashby", "https://jobs.ashbyhq.com"),
    ],
    {
        "We Work Remotely", "Remote OK", "Himalayas", "Jobicy", "Arbeitnow",
        "GetOnBoard", "Remotive", "AI Dev Jobs", "Greenhouse", "Lever", "Ashby",
        "LinkedIn",
    },
    {"Careerjet", "Jobright", "TECLA", "Torre"},
)

FREELANCE_PLATFORMS = _platforms(
    "Freelance y proyectos",
    [
        ("Upwork", "https://www.upwork.com"),
        ("Freelancer", "https://www.freelancer.com"),
        ("PeoplePerHour", "https://www.peopleperhour.com"),
        ("Fiverr", "https://www.fiverr.com"),
        ("Guru", "https://www.guru.com"),
        ("Codeable", "https://codeable.io"),
        ("Lemon.io", "https://lemon.io"),
        ("A.Team", "https://www.a.team"),
        ("Braintrust", "https://www.usebraintrust.com"),
        ("Gun.io", "https://gun.io"),
        ("Contra", "https://contra.com"),
        ("ClearVoice", "https://www.clearvoice.com"),
        ("TaskRabbit", "https://www.taskrabbit.com"),
        ("User Interviews", "https://www.userinterviews.com"),
        ("Textbroker", "https://www.textbroker.com"),
        ("Dribbble Jobs", "https://dribbble.com/jobs"),
        ("Scribie", "https://scribie.com"),
        ("Rev", "https://www.rev.com"),
        ("Preply", "https://preply.com"),
        ("DesignCrowd", "https://www.designcrowd.com"),
        ("99designs", "https://99designs.com"),
        ("Behance Jobs", "https://www.behance.net/joblist"),
        ("SolidGigs", "https://solidgigs.com"),
        ("Freelancermap", "https://www.freelancermap.com/projects/remote.html"),
        ("Vollna", "https://www.vollna.com"),
        ("Freel.ca", "https://freel.ca"),
        ("Workana", "https://www.workana.com"),
        ("Truelancer", "https://www.truelancer.com"),
        ("WriterAccess", "https://www.writeraccess.com"),
        ("Clickworker", "https://www.clickworker.com"),
        ("Appen", "https://appen.com"),
        ("DataAnnotation", "https://www.dataannotation.tech"),
        ("Outlier AI", "https://outlier.ai"),
        ("Toloka", "https://toloka.ai"),
        ("UserTesting", "https://www.usertesting.com"),
        ("Respondent", "https://www.respondent.io"),
        ("Cambly", "https://www.cambly.com"),
        ("Teachaway", "https://www.teachaway.com"),
    ],
    {"Freelancer", "Freelancermap", "Workana", "PeoplePerHour", "Truelancer"},
)

PLATFORMS = sorted(
    EMPLOYMENT_PLATFORMS + FREELANCE_PLATFORMS,
    key=lambda platform: platform.south_america_rank,
)


def validate_platform_catalog(platforms: list[Platform] = PLATFORMS) -> None:
    names = [platform.name for platform in platforms]
    duplicated = sorted({name for name in names if names.count(name) > 1})
    if duplicated:
        raise ValueError(f"Plataformas duplicadas en el catalogo: {', '.join(duplicated)}")


# Cuantas candidatas descubiertas se muestran como maximo por categoria (evita
# que el directorio del reporte se sature con cientos de enlaces).
MAX_DISCOVERED_PER_CATEGORY = 40


def report_platforms() -> tuple[list[Platform], list[Platform]]:
    """Fusiona semillas estaticas y candidatas descubiertas, sin marcarlas integradas."""
    existing = {platform.url.split("//", 1)[-1].split("/", 1)[0].removeprefix("www.") for platform in PLATFORMS}
    candidates = []
    for item in discovered_platforms():
        if item["domain"] in existing:
            continue
        category = "Freelance y proyectos" if item["category"] == "freelance" else "Empleo remoto"
        candidates.append(Platform(item["name"], item["url"], category, False, 99))
    discovered_employment = [item for item in candidates if item.category == "Empleo remoto"]
    discovered_freelance = [item for item in candidates if item.category == "Freelance y proyectos"]
    employment = EMPLOYMENT_PLATFORMS + discovered_employment[:MAX_DISCOVERED_PER_CATEGORY]
    freelance = FREELANCE_PLATFORMS + discovered_freelance[:MAX_DISCOVERED_PER_CATEGORY]
    return employment, freelance