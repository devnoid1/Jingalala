"""Static / CSV-backed company registries (no network access)."""

from .tier1_companies import TIER1_REGISTRY, Tier1Company
from .nifty500_registry import NIFTY_500_REGISTRY, Nifty500Company, get_all_nifty500_companies
from .sp500_registry import SP500_REGISTRY, get_all_sp500_companies
from .fmcg_quickcommerce_registry import FMCGCompany, get_all_fmcg_companies
from .bfsi_registry import BFSICompany, get_all_bfsi_companies
from .manufacturing_registry import ManufacturingCompany, get_all_manufacturing_companies
from .construction_materials_testing_registry import (
    ConstructionMaterialsCompany,
    get_all_construction_materials_companies,
)
from .nontech_5000_registry import NonTechCompany, get_all_nontech_5000_companies
from .unified_directory import DirectoryCompany, get_all_directory_companies, search_directory

__all__ = [
    "TIER1_REGISTRY",
    "Tier1Company",
    "NIFTY_500_REGISTRY",
    "Nifty500Company",
    "get_all_nifty500_companies",
    "SP500_REGISTRY",
    "get_all_sp500_companies",
    "FMCGCompany",
    "get_all_fmcg_companies",
    "BFSICompany",
    "get_all_bfsi_companies",
    "ManufacturingCompany",
    "get_all_manufacturing_companies",
    "ConstructionMaterialsCompany",
    "get_all_construction_materials_companies",
    "NonTechCompany",
    "get_all_nontech_5000_companies",
    "DirectoryCompany",
    "get_all_directory_companies",
    "search_directory",
]
