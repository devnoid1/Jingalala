"""
src/contact_intelligence — Contact Intelligence & Graph Mining

Adds decision-maker intelligence and graph-based ranking on top of the
discovery layer, supporting both technical leadership and non-tech managerial / HR
decision-makers.
"""

from .role_hierarchy import RoleTier, RoleHierarchy, HierarchyScore
from .contact_graph import ContactGraph, ContactGraphBuilder, GraphNode, GraphEdge
from .graph_ranker import GraphRanker, RankedContact
from .intelligence_engine import IntelligenceEngine, get_engine
from .hr_manager_discoverer import HRManagerDiscoverer, HiringContact
from .proactive_outreach import ProactiveOutreachComposer, ProactiveOutreachDraft

__all__ = [
    "RoleTier",
    "RoleHierarchy",
    "HierarchyScore",
    "ContactGraph",
    "ContactGraphBuilder",
    "GraphNode",
    "GraphEdge",
    "GraphRanker",
    "RankedContact",
    "IntelligenceEngine",
    "get_engine",
    "HRManagerDiscoverer",
    "HiringContact",
    "ProactiveOutreachComposer",
    "ProactiveOutreachDraft",
]
