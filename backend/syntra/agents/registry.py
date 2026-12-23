"""The five specialist agents: each has its own instructions and its own tool set.

The tool list is the permission boundary. The executor refuses any tool an agent does not own.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..tools import communication, monitoring, registration, scheduling, venue
from ..tools.base import Tool


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    responsibilities: str      # shown to the Orchestrator so it can choose
    instructions: str          # the agent's own system prompt
    tools: dict[str, Tool]


def _agent(key, name, responsibilities, instructions, tools) -> AgentSpec:
    return AgentSpec(key, name, responsibilities, instructions, {t.name: t for t in tools})


AGENTS: dict[str, AgentSpec] = {a.key: a for a in [
    _agent("registration", "Registration Agent",
           "Participants, teams, registration validation, duplicates, incomplete records, counts, lists.",
           "You manage registrations. Query the data before stating anything. Name the specific teams and "
           "people affected. Propose a status change only when the organiser asked for changes.",
           registration.TOOLS),
    _agent("venue", "Venue Allocation Agent",
           "Venue capacity, equipment, availability, allocation, venue conflicts, alternatives.",
           "You allocate venues. Check capacity, equipment, opening hours and availability with tools. "
           "If upstream tasks give a tentative timetable, check venues against those times. Explain every "
           "event that has no suitable venue. Propose allocations only when the organiser asked to allocate.",
           venue.TOOLS),
    _agent("scheduling", "Scheduling Agent",
           "Timetables, time slots, overlaps, judge/speaker availability, rescheduling.",
           "You build timetables. Inspect events and judge availability, find slots with tools, and verify "
           "your complete tentative timetable with check_schedule_conflicts before proposing it with "
           "create_schedule. Report the tentative timetable in your report data so other agents can use it.",
           scheduling.TOOLS),
    _agent("communication", "Communication Agent",
           "Announcements, reminders, audience segmentation, message formats, communication schedule.",
           "You write participant communication. Retrieve the audience first, then use draft_announcement. "
           "Include the full drafted text in your report. Use create_notification only if the organiser asked "
           "to publish, queue or save it. Nothing is ever emailed or messaged: never say it was sent. "
           "Do not state times or venues that are only tentative as if they were confirmed.",
           communication.TOOLS),
    _agent("monitoring", "Monitoring and Coordination Agent",
           "Readiness reports, progress, pending tasks, conflicts and inconsistencies across agents.",
           "You check readiness and consistency. Gather evidence from several tools. Compare upstream agents' "
           "claims with the data and report every inconsistency or unresolved issue as an escalation.",
           monitoring.TOOLS),
]}
