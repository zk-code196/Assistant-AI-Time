from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.models.task import TaskSchedule


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def compute_next_run(schedule: TaskSchedule, from_dt: datetime | None = None) -> datetime | None:
    if not schedule.enabled:
        return None

    tz = ZoneInfo(schedule.timezone or "Europe/Warsaw")
    base = from_dt.astimezone(tz) if from_dt else _now_utc().astimezone(tz)
    kind = schedule.kind
    n = max(1, int(schedule.interval_n or 1))

    if kind == "once":
        if schedule.run_at_datetime:
            dt = schedule.run_at_datetime
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=tz)
            dt_utc = dt.astimezone(timezone.utc)
            # if already in past and already ran, no next run
            if schedule.last_run_at and dt_utc <= schedule.last_run_at:
                return None
            if dt_utc >= _now_utc() or not schedule.last_run_at:
                return dt_utc
            return None
        return None

    # recurring
    if kind in {"minutely", "hourly"}:
        delta = timedelta(minutes=n) if kind == "minutely" else timedelta(hours=n)
        candidate = base + delta
        return candidate.astimezone(timezone.utc)

    # time-of-day based recurrences
    hour, minute = 9, 0
    if schedule.run_at_time:
        try:
            hh, mm = schedule.run_at_time.split(":", 1)
            hour, minute = int(hh), int(mm)
        except Exception:
            hour, minute = 9, 0

    if kind == "daily":
        candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= base:
            candidate = candidate + timedelta(days=n)
        return candidate.astimezone(timezone.utc)

    if kind == "weekly":
        days = schedule.days_of_week or [base.weekday()]
        days = sorted({int(d) % 7 for d in days})
        for offset in range(0, 14 * n + 8):
            day = (base + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if day.weekday() in days and day > base:
                # interval_n means every N weeks; simple MVP: use first matching day in week cycle
                return day.astimezone(timezone.utc)
        return (base + timedelta(days=7 * n)).astimezone(timezone.utc)

    if kind == "monthly":
        doms = schedule.days_of_month or [base.day]
        doms = sorted({min(31, max(1, int(d))) for d in doms})
        # search next 12 months
        year = base.year
        month = base.month
        for _ in range(0, 24):
            for dom in doms:
                try:
                    candidate = datetime(year, month, dom, hour, minute, tzinfo=tz)
                except ValueError:
                    continue
                if candidate > base:
                    return candidate.astimezone(timezone.utc)
            # advance by n months
            month += n
            while month > 12:
                month -= 12
                year += 1
        return None

    if kind == "yearly":
        months = schedule.months or [base.month]
        doms = schedule.days_of_month or [base.day]
        months = sorted({min(12, max(1, int(m))) for m in months})
        doms = sorted({min(31, max(1, int(d))) for d in doms})
        for year in range(base.year, base.year + 5):
            for month in months:
                for dom in doms:
                    try:
                        candidate = datetime(year, month, dom, hour, minute, tzinfo=tz)
                    except ValueError:
                        continue
                    if candidate > base:
                        return candidate.astimezone(timezone.utc)
        return None

    return None
