"""Registro único de conectores activos por tipo de oportunidad."""

from connectors.aidevboard import AIDevBoardConnector
from connectors.arbeitnow import ArbeitnowConnector
from connectors.ats import ATSConnector
from connectors.europe_tech import EuropeTechConnector
from connectors.fourdayweek import FourDayWeekConnector
from connectors.freelancer import FreelancerConnector
from connectors.freelancermap import FreelancermapConnector
from connectors.getonbrd import GetOnBoardConnector
from connectors.github_jobs import GitHubJobsConnector
from connectors.himalayas import HimalayasConnector
from connectors.hn_hiring import HNHiringConnector
from connectors.jobicy import JobicyConnector
from connectors.jobspresso import JobspressoConnector
from connectors.linkedin import LinkedInConnector
from connectors.nodesk import NoDeskConnector
from connectors.peoplehour import PeopleHourConnector
from connectors.remotefirstjobs import RemoteFirstJobsConnector
from connectors.remotive import RemotiveConnector
from connectors.remoteok import RemoteOKConnector
from connectors.rwfa import RealWorkFromAnywhereConnector
from connectors.torre import TorreConnector
from connectors.truelancer import TruelancerConnector
from connectors.workana import WorkanaConnector
from connectors.workingnomads import WorkingNomadsConnector
from connectors.wwr import WWRConnector

# GuruConnector no está activo: Guru ahora exige inicio de sesión incluso para
# listar proyectos ("Find a Job" redirige a login.aspx), por lo que ya no hay
# forma pública de leer ofertas. Se deja el conector en connectors/guru.py por
# si la plataforma vuelve a exponer un listado público en el futuro.

EMPLOYMENT_CONNECTOR_TYPES = (
	RemoteOKConnector,
	GetOnBoardConnector,
	HimalayasConnector,
	JobicyConnector,
	ArbeitnowConnector,
	WWRConnector,
	RemotiveConnector,
	RemoteFirstJobsConnector,
	RealWorkFromAnywhereConnector,
	FourDayWeekConnector,
	AIDevBoardConnector,
	TorreConnector,
	WorkingNomadsConnector,
	NoDeskConnector,
	JobspressoConnector,
	ATSConnector,
	LinkedInConnector,
	GitHubJobsConnector,
	HNHiringConnector,
	EuropeTechConnector,
)

FREELANCE_CONNECTOR_TYPES = (
	FreelancerConnector,
	WorkanaConnector,
	PeopleHourConnector,
	TruelancerConnector,
	FreelancermapConnector,
)


def build_connectors(connector_types):
	return [connector_type() for connector_type in connector_types]


