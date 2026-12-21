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
    "Jobright": 15,
    "ZipRecruiter": 16,
    "Haystack Jobs": 17,
    "Built In": 18,
    "Hiring.cafe": 19,
    "Remote First Jobs": 20,
    "Real Work From Anywhere": 21,
    "Remote Rocketship": 22,
    "Careerjet": 23,
    "AI Dev Jobs": 24,
    "BairesDev": 25,
    "Revelo": 26,
    "BEON.tech": 27,
    "Talently": 28,
    "LatamCent": 29,
    "Nearsure": 30,
    "Turing": 31,
    "Jobsity": 32,
    "Encora": 33,
    "Softtek": 34,
    "CloudDevs": 35,
    "Interfell": 36,
    "Awana": 37,
    "Lumenalta": 38,
    "Jobgether": 39,
    "NomadAZ": 40,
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
        ("GitHub", "https://github.com"),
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
        ("Jobright", "https://jobright.ai/jobs"),
        ("ZipRecruiter", "https://www.ziprecruiter.com/Jobs/Remote-Software-Engineer"),
        ("Haystack Jobs", "https://haystackapp.io/jobs"),
        ("Built In", "https://builtin.com/jobs/remote"),
        ("Hiring.cafe", "https://hiring.cafe"),
        ("Remote First Jobs", "https://remotefirstjobs.com"),
        ("4 Day Week", "https://4dayweek.io/remote-jobs"),
        ("Remote Rocketship", "https://www.remoterocketship.com"),
        ("Welcome to the Jungle (Otta)", "https://www.welcometothejungle.com/en/jobs"),
        ("Levels.fyi Jobs", "https://www.levels.fyi/jobs"),
        ("Dice", "https://www.dice.com/jobs/q-remote+software+engineer-jobs"),
        ("Glassdoor", "https://www.glassdoor.com/Job/remote-software-engineer-jobs-SRCH_IL.0,6_IS11047_KO7,24.htm"),
        ("Jobgether", "https://jobgether.com/remote-jobs"),
        ("NomadAZ", "https://thenomadaz.com"),
        ("Landed", "https://landed.jobs"),
        ("EchoJobs", "https://echojobs.io"),
        ("TrueUp", "https://www.trueup.io/jobs"),
        ("Work at a Startup (YC)", "https://www.workatastartup.com/jobs"),
        ("Deel Jobs", "https://www.deel.com/jobs"),
        ("Remote.com Jobs", "https://remote.com/jobs"),
        ("Careerjet", "https://www.careerjet.com"),
        ("AI Dev Jobs", "https://aidevboard.com"),
        ("Hiring LATAM", "https://hiring.lat"),
        ("Findjobit", "https://findjobit.com/jobs"),
        ("RemoteJobs.lat", "https://remotejobs.lat"),
        ("JobsCollider", "https://jobscollider.com/remote-jobs"),
        ("Real Work From Anywhere", "https://www.realworkfromanywhere.com"),
        ("Remote Backend Jobs", "https://www.remotebackendjobs.com"),
        ("Remote Frontend Jobs", "https://www.remotefrontendjobs.com"),
        ("Workew", "https://workew.com"),
        ("Jobicy", "https://jobicy.com"),
        ("Arbeitnow", "https://arbeitnow.com"),
        ("GetOnBoard", "https://www.getonbrd.com"),
        ("Remotive", "https://remotive.com"),
        ("Greenhouse", "https://boards.greenhouse.io"),
        ("Lever", "https://jobs.lever.co"),
        ("Ashby", "https://jobs.ashbyhq.com"),
        ("Workable", "https://apply.workable.com"),
        ("SmartRecruiters", "https://jobs.smartrecruiters.com"),
    ],
    {
        "We Work Remotely", "Remote OK", "Himalayas", "Jobicy", "Arbeitnow",
        "GetOnBoard", "Remotive", "Remote First Jobs", "Real Work From Anywhere",
        "4 Day Week", "Working Nomads", "NoDesk", "Jobspresso", "AI Dev Jobs",
        "Greenhouse", "Lever", "Ashby", "Workable", "SmartRecruiters",
        "LinkedIn", "GitHub",
    },
    {
        "Careerjet", "Jobright", "ZipRecruiter", "Haystack Jobs", "Torre",
        "Built In", "Hiring.cafe", "Remote Rocketship", "Welcome to the Jungle (Otta)",
        "Levels.fyi Jobs", "Dice", "Glassdoor", "Jobgether", "NomadAZ", "Landed",
        "Work at a Startup (YC)", "Deel Jobs", "Remote.com Jobs", "Hiring LATAM",
        "RemoteJobs.lat", "Findjobit",
    },
)

# --- Agencias de staffing LATAM -------------------------------------------------
# Reclutadoras/redes de talento con alta contratacion LatAm para empresas de EE. UU.
# y el mundo. No estan automatizadas (login/por invitation); quedan como busqueda
# manual recomendada con prioridad regional.
STAFFING_PLATFORMS = _platforms(
    "Agencias de staffing LATAM",
    [
        ("BairesDev", "https://www.bairesdev.com/careers/"),
        ("Revelo", "https://www.revelo.com"),
        ("BEON.tech", "https://beon.tech"),
        ("Toptal", "https://www.toptal.com"),
        ("Andela", "https://andela.com"),
        ("Talently", "https://talently.tech"),
        ("LatamCent", "https://www.latamcent.com"),
        ("TECLA", "https://app.tecla.io/jobs"),
        ("Nearsure", "https://www.nearsure.com"),
        ("Turing", "https://www.turing.com"),
        ("Jobsity", "https://www.jobsity.com"),
        ("Encora", "https://www.encora.com"),
        ("Softtek", "https://www.softtek.com"),
        ("FullStack Labs", "https://www.fullstacklabs.co/careers"),
        ("Simera", "https://www.simera.io"),
        ("HireLatam", "https://hirelatam.com"),
        ("Framework Science", "https://www.frameworkscience.com"),
        ("Webcreek", "https://webcreek.com"),
        ("Rootstrap", "https://www.rootstrap.com/careers"),
        ("Gorilla Logic", "https://gorillalogic.com/careers"),
        ("Avenue Code", "https://www.avenuecode.com/careers"),
        ("Clevertech", "https://clevertech.biz/careers"),
        ("X-Team", "https://x-team.com"),
        ("Strider", "https://www.onstrider.com"),
        ("Terminal", "https://www.terminal.io"),
        ("Uplers", "https://www.uplers.com"),
        ("Near", "https://www.near.io"),
        ("Remote Leverage", "https://remoteleverage.com"),
        ("CloudDevs", "https://clouddevs.com"),
        ("Interfell", "https://www.interfell.com"),
        ("Awana", "https://www.awana.io"),
        ("LatHire", "https://lathire.com"),
        ("Lumenalta", "https://lumenalta.com/jobs"),
        ("DaCodes", "https://dacodes.com/careers"),
        ("Devsu", "https://apply.workable.com/devsu/"),
        ("Zipdev", "https://apply.workable.com/zipdev/"),
        ("Praxent", "https://boards.greenhouse.io/praxent"),
        ("Distillery", "https://distillery.com/careers/"),
        ("Jalasoft", "https://www.jalasoft.com/careers"),
        ("Zemoga", "https://www.zemoga.com/careers"),
        ("Wizeline", "https://www.wizeline.com/careers/"),
        ("Perficient", "https://www.perficient.com/careers"),
        ("HatchWorks", "https://hatchworks.com/careers/"),
        ("AgileEngine", "https://agileengine.com/careers/"),
        ("Next Idea Tech", "https://nextideatech.com/careers"),
        ("Trio", "https://trio.dev/careers/"),
        ("Koombea", "https://www.koombea.com/careers/"),
        ("Azumo", "https://azumo.com/careers"),
    ],
    {"Devsu", "Zipdev", "Praxent"},
    {
        "BairesDev", "Revelo", "BEON.tech", "Toptal", "Andela", "Talently",
        "LatamCent", "TECLA", "Nearsure", "Turing", "Jobsity", "Encora", "Softtek",
        "FullStack Labs", "Simera", "HireLatam", "Framework Science", "Webcreek",
        "Rootstrap", "Gorilla Logic", "Avenue Code", "Clevertech", "X-Team",
        "Strider", "Terminal", "Uplers", "Near", "Remote Leverage",
        "CloudDevs", "Interfell", "Awana", "LatHire", "Lumenalta", "DaCodes",
        "Distillery", "Jalasoft", "Zemoga", "Wizeline", "Perficient", "HatchWorks",
        "AgileEngine", "Next Idea Tech", "Trio", "Koombea", "Azumo",
    },
)

# --- Agencias de staffing ecommerce / marketing ---------------------------------
# Marketplace y staffing especializados en e-commerce (Shopify, Amazon, D2C) y
# marketing digital: expertos Shopify, growth, paid media, CX/soporte y VAs.
ECOMMERCE_STAFFING_PLATFORMS = _platforms(
    "Staffing ecommerce y marketing",
    [
        ("Storetasker", "https://www.storetasker.com"),
        ("HeyCarson", "https://www.heycarson.com"),
        ("MarketerHire", "https://marketerhire.com"),
        ("Mayple", "https://www.mayple.com"),
        ("GrowthAssistant", "https://www.growthassistant.com"),
        ("Somewhere", "https://www.somewhere.com"),
        ("TalentPop", "https://talentpop.com"),
        ("CrewBloom", "https://www.crewbloom.com"),
        ("PartnerHero", "https://partnerhero.com"),
        ("SupportNinja", "https://www.supportninja.com"),
        ("ModSquad", "https://modsquad.com"),
        ("Peak Support", "https://www.peaksupport.io"),
        ("Wing Assistant", "https://wingassistant.com"),
        ("Virtual Latinos", "https://virtuallatinos.com"),
        ("Remotely Talents", "https://www.remotelytalents.com"),
        ("Activate Talent", "https://www.activatetalent.com"),
        ("Micro1", "https://www.micro1.ai"),
        ("Pavago", "https://pavago.com"),
        ("Upstack", "https://upstack.com"),
    ],
    None,
    {
        "Storetasker", "HeyCarson", "MarketerHire", "Mayple", "GrowthAssistant",
        "Somewhere", "TalentPop", "CrewBloom", "PartnerHero", "SupportNinja",
        "ModSquad", "Peak Support", "Wing Assistant", "Virtual Latinos",
        "Remotely Talents", "Activate Talent", "Micro1", "Pavago", "Upstack",
    },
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
    EMPLOYMENT_PLATFORMS + FREELANCE_PLATFORMS + STAFFING_PLATFORMS + ECOMMERCE_STAFFING_PLATFORMS,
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


def report_platforms() -> tuple[list[Platform], list[Platform], list[Platform]]:
    """Fusiona semillas estaticas y candidatas descubiertas, sin marcarlas integradas.

    Devuelve (empleo, freelance, staffing) donde staffing agrupa las agencias
    LATAM y las de ecommerce/marketing.
    """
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
    staffing = STAFFING_PLATFORMS + ECOMMERCE_STAFFING_PLATFORMS
    return employment, freelance, staffing