"""PHASE_05 routes (openapi-draft 0.15.0-draft, steps 05.4 / 05.6). Every path is in the contract (route
parity); the two operations kept PLANNED (``getProgramMaterialRequirements``, ``screenCapacity``) are not
routed."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import capacity_views as C
from . import integration_views as I
from . import maintenance_views as M
from . import program_views as P
from . import resource_views as R
from . import schedule_views as S

U = "<uuid:{}>".format
PL = "planning"
RS = "resources"
MT = "maintenance"

urlpatterns: list[URLPattern] = [
    # page 30 / 32: programs, forecast, consumption, demand
    path(f"{PL}/programs", P.ProgramsView.as_view()),
    path(f"{PL}/programs/{U('program_id')}", P.ProgramView.as_view()),
    path(f"{PL}/programs/{U('program_id')}/versions", P.ProgramVersionsView.as_view()),
    path(f"{PL}/program-versions/{U('program_version_id')}", P.ProgramVersionView.as_view()),
    path(f"{PL}/program-versions/{U('program_version_id')}/forecast-lines", P.ForecastLinesView.as_view()),
    path(f"{PL}/forecast-lines/{U('forecast_line_id')}", P.ForecastLineView.as_view()),
    path(f"{PL}/forecast-lines/{U('forecast_line_id')}/remove", P.RemoveForecastLineView.as_view()),
    path(f"{PL}/program-versions/{U('program_version_id')}/submit", P.SubmitProgramVersionView.as_view()),
    path(f"{PL}/program-versions/{U('program_version_id')}/approve", P.ApproveProgramVersionView.as_view()),
    path(f"{PL}/program-versions/{U('program_version_id')}/reject", P.RejectProgramVersionView.as_view()),
    path(
        f"{PL}/program-versions/{U('program_version_id')}/aggregate-demand", P.AggregateDemandView.as_view()
    ),
    path(f"{PL}/forecast-consumption/preview", P.PreviewForecastConsumptionView.as_view()),
    path(
        f"{PL}/program-versions/{U('program_version_id')}/consumptions", P.ForecastConsumptionsView.as_view()
    ),
    path(
        f"{PL}/program-versions/{U('program_version_id')}/consume", P.ApplyForecastConsumptionView.as_view()
    ),
    path(f"{PL}/demands", P.DemandsView.as_view()),
    # page 26 / 29 / 46: lines, calendars, roster
    path(f"{RS}/lines", R.LinesView.as_view()),
    path(f"{RS}/lines/{U('line_id')}", R.LineView.as_view()),
    path(f"{RS}/calendars", R.CalendarsView.as_view()),
    path(f"{RS}/calendars/{U('calendar_id')}", R.CalendarView.as_view()),
    path(f"{RS}/calendars/{U('calendar_id')}/revisions", R.CalendarRevisionsView.as_view()),
    path(f"{RS}/calendar-revisions/{U('calendar_revision_id')}", R.CalendarRevisionView.as_view()),
    path(
        f"{RS}/calendar-revisions/{U('calendar_revision_id')}/submit", R.SubmitCalendarRevisionView.as_view()
    ),
    path(
        f"{RS}/calendar-revisions/{U('calendar_revision_id')}/approve",
        R.ApproveCalendarRevisionView.as_view(),
    ),
    path(
        f"{RS}/calendar-revisions/{U('calendar_revision_id')}/reject", R.RejectCalendarRevisionView.as_view()
    ),
    path(
        f"{RS}/calendar-revisions/{U('calendar_revision_id')}/working-windows",
        R.CalendarWorkingWindowsView.as_view(),
    ),
    path(f"{RS}/workforce", R.MembersView.as_view()),
    path(f"{RS}/workforce/{U('member_id')}", R.MemberView.as_view()),
    path(f"{RS}/workforce/{U('member_id')}/skills", R.MemberSkillsView.as_view()),
    path(f"{RS}/member-skills/{U('skill_validity_id')}/approve", R.ApproveMemberSkillView.as_view()),
    path(f"{RS}/member-skills/{U('skill_validity_id')}/reject", R.RejectMemberSkillView.as_view()),
    path(f"{RS}/member-skills/{U('skill_validity_id')}/revoke", R.RevokeMemberSkillView.as_view()),
    path(f"{RS}/workforce/{U('member_id')}/absences", R.AbsencesView.as_view()),
    path(f"{RS}/absences/{U('absence_id')}/cancel", R.CancelAbsenceView.as_view()),
    path(f"{RS}/shift-assignments", R.ShiftAssignmentsView.as_view()),
    path(f"{RS}/shift-assignments/{U('shift_assignment_id')}/end", R.EndShiftAssignmentView.as_view()),
    # page 27: capacity
    path(f"{PL}/capacity/available", C.AvailableCapacityView.as_view()),
    # page 28: machines, downtime
    path(f"{MT}/machines", M.MachinesView.as_view()),
    path(f"{MT}/machines/{U('machine_id')}", M.MachineView.as_view()),
    path(f"{MT}/machines/{U('machine_id')}/approve-slots", M.ApproveMachineSlotsView.as_view()),
    path(f"{MT}/machines/{U('machine_id')}/retire", M.RetireMachineView.as_view()),
    path(f"{MT}/machines/{U('machine_id')}/calendar", M.MachineCalendarView.as_view()),
    path(f"{MT}/downtimes", M.DowntimesView.as_view()),
    path(f"{MT}/downtimes/{U('downtime_id')}", M.DowntimeView.as_view()),
    path(f"{MT}/downtimes/{U('downtime_id')}/release", M.ReleaseDowntimeView.as_view()),
    path(f"{MT}/downtimes/{U('downtime_id')}/cancel", M.CancelDowntimeView.as_view()),
    # page 31: scenarios, transfers, estimates, runs
    path(f"{PL}/capacity-scenarios", C.ScenariosView.as_view()),
    path(f"{PL}/capacity-scenarios/{U('scenario_id')}", C.ScenarioView.as_view()),
    path(f"{PL}/capacity-scenarios/{U('scenario_id')}/transfers", C.TransfersView.as_view()),
    path(f"{PL}/resource-transfers/{U('transfer_id')}/remove", C.RemoveTransferView.as_view()),
    path(f"{PL}/resource-transfers/{U('transfer_id')}/approve", C.ApproveTransferView.as_view()),
    path(f"{PL}/resource-transfers/{U('transfer_id')}/reject", C.RejectTransferView.as_view()),
    path(f"{PL}/capacity-scenarios/{U('scenario_id')}/estimates", C.EstimatesView.as_view()),
    path(f"{PL}/estimates/{U('estimate_id')}/approve", C.ApproveEstimateView.as_view()),
    path(f"{PL}/estimates/{U('estimate_id')}/reject", C.RejectEstimateView.as_view()),
    path(f"{PL}/capacity-scenarios/{U('scenario_id')}/runs", C.RunsView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}", C.RunView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/cancel", C.CancelRunView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/allocations", C.RunAllocationsView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/violations", C.RunViolationsView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/impact", C.RunImpactView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/approve", C.ApproveRunView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/reject", C.RejectRunView.as_view()),
    path(f"{PL}/scenario-runs/{U('run_id')}/apply", C.ApplyRunView.as_view()),
    # page 31 / 33 / 3: committed schedule, commitments, FastTrack, control tower
    path(f"{PL}/schedule-versions", S.ScheduleVersionsView.as_view()),
    path(f"{PL}/schedule-versions/{U('schedule_version_id')}", S.ScheduleVersionView.as_view()),
    path(f"{PL}/operation-schedule", S.OperationScheduleView.as_view()),
    path(f"{PL}/schedule-versions/{U('schedule_version_id')}/repair", S.ScheduleRepairView.as_view()),
    path(f"{PL}/commitments", S.CommitmentsView.as_view()),
    path(f"{PL}/commitments/{U('commitment_id')}", S.CommitmentView.as_view()),
    path(f"{PL}/fasttrack-requests", S.FastTracksView.as_view()),
    path(f"{PL}/fasttrack-requests/{U('fasttrack_request_id')}/approve", S.ApproveFastTrackView.as_view()),
    path(f"{PL}/fasttrack-requests/{U('fasttrack_request_id')}/reject", S.RejectFastTrackView.as_view()),
    path(f"{PL}/fasttrack-requests/{U('fasttrack_request_id')}/withdraw", S.WithdrawFastTrackView.as_view()),
    path(f"{PL}/control-tower", S.ControlTowerView.as_view()),
    # 05.6: input freshness + repair-need queue of the committed schedule
    path(f"{PL}/input-freshness", I.InputFreshnessView.as_view()),
    path(f"{PL}/repair-needs", I.RepairNeedsView.as_view()),
    path(f"{PL}/repair-needs/{U('repair_need_id')}", I.RepairNeedView.as_view()),
    path(f"{PL}/repair-needs/{U('repair_need_id')}/resolve", I.ResolveRepairNeedView.as_view()),
]
