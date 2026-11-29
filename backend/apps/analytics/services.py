import datetime
import zoneinfo
from decimal import Decimal
from django.conf import settings
from django.db.models import Q
from apps.pos.models import Invoice, InvoiceStatus, InvoiceItem
from apps.appointments.models import Appointment, AppointmentStatus


def get_revenue_graph_data(salon, branch=None, mode='week', target_date=None):
    """
    Computes accurate, tenant-isolated Day / Week / Month Revenue Graph data.
    
    Modes:
    1. DAY   – Current day's hourly revenue (24 hourly buckets).
    2. WEEK  – Last 7 days' daily revenue (7 daily buckets).
    3. MONTH – Last 30 days' weekly revenue (weekly buckets, max 5 buckets).
    
    Adheres strictly to SaaS business rules:
    - Timezone: Uses salon's configured timezone (defaults to settings.TIME_ZONE or Asia/Kolkata).
    - Preserves zero-revenue buckets.
    - Guarantees period_total matches the sum of graph bucket values to the exact cent.
    - Category totals: Salon Services, Retail Products, and Packages & Offers.
    - Accurate completed booking counts.
    - Salon ID and Branch ID filtering.
    - Prevents duplicate revenue counting between invoices and appointments.
    """
    # 1. Resolve Salon Timezone
    tz_str = getattr(salon, 'timezone', None) or getattr(settings, 'TIME_ZONE', 'Asia/Kolkata') or 'Asia/Kolkata'
    try:
        tz = zoneinfo.ZoneInfo(tz_str)
    except Exception:
        tz = zoneinfo.ZoneInfo('Asia/Kolkata')

    # 2. Reference Date in Salon Timezone
    from django.utils import timezone
    now_in_tz = timezone.now().astimezone(tz)
    if target_date is None:
        ref_date = now_in_tz.date()
    elif isinstance(target_date, str):
        try:
            ref_date = datetime.date.fromisoformat(target_date.strip())
        except (ValueError, TypeError):
            ref_date = now_in_tz.date()
    elif isinstance(target_date, datetime.datetime):
        ref_date = target_date.astimezone(tz).date()
    elif isinstance(target_date, datetime.date):
        ref_date = target_date
    else:
        ref_date = now_in_tz.date()

    # 3. Determine Mode
    norm_mode = str(mode or 'week').lower().strip()
    if norm_mode in ['day', 'today', 'daily', '1d', '24h', '1']:
        selected_mode = 'day'
        interval_label = 'hourly'
    elif norm_mode in ['month', '30d', '30_days', 'last_30', '30', 'monthly']:
        selected_mode = 'month'
        interval_label = 'weekly'
    else:
        selected_mode = 'week'
        interval_label = 'daily'

    # 4. Construct Buckets & Date Range
    buckets = []
    if selected_mode == 'day':
        start_date = ref_date
        end_date = ref_date
        start_dt = datetime.datetime.combine(ref_date, datetime.time(0, 0, 0), tzinfo=tz)
        end_dt = datetime.datetime.combine(ref_date, datetime.time(23, 59, 59, 999999), tzinfo=tz)

        for h in range(24):
            b_start = datetime.datetime.combine(ref_date, datetime.time(h, 0, 0), tzinfo=tz)
            b_end = datetime.datetime.combine(ref_date, datetime.time(h, 59, 59, 999999), tzinfo=tz)
            # Format: "12 AM", "1 AM", ..., "12 PM", "1 PM", ...
            hour_12 = b_start.strftime('%I %p').lstrip('0') or '12 AM'
            time_24 = f"{h:02d}:00"
            buckets.append({
                'bucket': h,
                'label': hour_12,
                'display_label': f"{hour_12} ({time_24})",
                'time': time_24,
                'date': hour_12,  # Compatible with RevenueChart x-axis
                'timestamp': b_start.isoformat(),
                'start_time': b_start.isoformat(),
                'end_time': b_end.isoformat(),
                'revenue': Decimal('0.00'),
                'appointments': 0,
                'bookings': 0,
                'completed_bookings': 0,
                '_hour': h,
            })

        def find_bucket(dt):
            h = dt.hour
            return buckets[h] if 0 <= h < 24 else None

    elif selected_mode == 'week':
        # 7 consecutive daily buckets ending on ref_date
        start_date = ref_date - datetime.timedelta(days=6)
        end_date = ref_date
        start_dt = datetime.datetime.combine(start_date, datetime.time(0, 0, 0), tzinfo=tz)
        end_dt = datetime.datetime.combine(end_date, datetime.time(23, 59, 59, 999999), tzinfo=tz)

        for i in range(7):
            d = start_date + datetime.timedelta(days=i)
            b_start = datetime.datetime.combine(d, datetime.time(0, 0, 0), tzinfo=tz)
            b_end = datetime.datetime.combine(d, datetime.time(23, 59, 59, 999999), tzinfo=tz)
            label = d.strftime('%a, %b %d')
            buckets.append({
                'bucket': i,
                'label': label,
                'display_label': label,
                'date': label,
                'iso_date': d.isoformat(),
                'timestamp': b_start.isoformat(),
                'start_time': b_start.isoformat(),
                'end_time': b_end.isoformat(),
                'revenue': Decimal('0.00'),
                'appointments': 0,
                'bookings': 0,
                'completed_bookings': 0,
                '_date': d,
            })

        def find_bucket(dt):
            d = dt.date() if isinstance(dt, datetime.datetime) else dt
            if start_date <= d <= end_date:
                idx = (d - start_date).days
                if 0 <= idx < len(buckets):
                    return buckets[idx]
            return None

    else:  # month
        # 30 consecutive calendar days ending on ref_date, split into max 5 weekly buckets
        start_date = ref_date - datetime.timedelta(days=29)
        end_date = ref_date
        start_dt = datetime.datetime.combine(start_date, datetime.time(0, 0, 0), tzinfo=tz)
        end_dt = datetime.datetime.combine(end_date, datetime.time(23, 59, 59, 999999), tzinfo=tz)

        cur_start = start_date
        b_idx = 0
        while cur_start <= end_date and b_idx < 5:
            cur_end = min(cur_start + datetime.timedelta(days=6), end_date)
            b_start = datetime.datetime.combine(cur_start, datetime.time(0, 0, 0), tzinfo=tz)
            b_end = datetime.datetime.combine(cur_end, datetime.time(23, 59, 59, 999999), tzinfo=tz)
            week_num = b_idx + 1
            label = f"Week {week_num}"
            disp_label = f"Week {week_num} ({cur_start.strftime('%b %d')} - {cur_end.strftime('%b %d')})"
            buckets.append({
                'bucket': b_idx,
                'label': label,
                'display_label': disp_label,
                'date': disp_label,
                'start_date': cur_start.isoformat(),
                'end_date': cur_end.isoformat(),
                'timestamp': b_start.isoformat(),
                'start_time': b_start.isoformat(),
                'end_time': b_end.isoformat(),
                'revenue': Decimal('0.00'),
                'appointments': 0,
                'bookings': 0,
                'completed_bookings': 0,
                '_w_start': cur_start,
                '_w_end': cur_end,
            })
            cur_start = cur_end + datetime.timedelta(days=1)
            b_idx += 1

        def find_bucket(dt):
            d = dt.date() if isinstance(dt, datetime.datetime) else dt
            for b in buckets:
                if b['_w_start'] <= d <= b['_w_end']:
                    return b
            return None

    # 5. Base Scoped Querysets
    invoices = Invoice.objects.filter(salon=salon)
    appts = Appointment.objects.filter(salon=salon)
    if branch:
        invoices = invoices.filter(branch=branch)
        appts = appts.filter(branch=branch)

    # 6. Fetch Paid Invoices
    # Filter broadly by UTC created_at / appointment date, then refine with exact tz item_dt
    paid_inv_qs = invoices.filter(
        status=InvoiceStatus.PAID
    ).filter(
        Q(created_at__gte=start_dt - datetime.timedelta(days=1), created_at__lte=end_dt + datetime.timedelta(days=1)) |
        Q(appointment__date__gte=start_date, appointment__date__lte=end_date)
    ).select_related('appointment').prefetch_related('items').distinct()

    # 7. Fetch Completed Appointments without Invoices
    completed_appts_no_inv_qs = appts.filter(
        status=AppointmentStatus.COMPLETED,
        invoice__isnull=True,
        date__gte=start_date,
        date__lte=end_date
    ).distinct()

    # 8. Fetch All Completed Appointments for Booking Counts
    completed_appts_all_qs = appts.filter(
        status=AppointmentStatus.COMPLETED,
        date__gte=start_date,
        date__lte=end_date
    ).distinct()

    # 9. Revenue & Category Attribution
    salon_services_rev = Decimal('0.00')
    retail_products_rev = Decimal('0.00')
    packages_offers_rev = Decimal('0.00')

    seen_inv_ids = set()
    for inv in paid_inv_qs:
        if inv.id in seen_inv_ids:
            continue
        seen_inv_ids.add(inv.id)

        # Attributed timestamp
        if inv.appointment:
            item_dt = datetime.datetime.combine(
                inv.appointment.date,
                inv.appointment.start_time or datetime.time(12, 0),
                tzinfo=tz
            )
        else:
            item_dt = inv.created_at.astimezone(tz)

        if not (start_dt <= item_dt <= end_dt):
            continue

        inv_amt = inv.total_amount or Decimal('0.00')

        b = find_bucket(item_dt)
        if b:
            b['revenue'] += inv_amt

        # Item-level Category Breakdown
        inv_items = list(inv.items.all())
        if inv_items:
            items_sum = sum(it.total_price for it in inv_items)
            for it in inv_items:
                share = (it.total_price / items_sum) * inv_amt if items_sum > Decimal('0.00') else Decimal('0.00')
                itype = (it.item_type or '').upper()
                if itype == 'PRODUCT' or it.product_id:
                    retail_products_rev += share
                elif itype == 'PACKAGE':
                    packages_offers_rev += share
                else:
                    salon_services_rev += share
        else:
            # Fallback for invoices without line items
            salon_services_rev += inv_amt

    # Completed Appointments without Invoice (Service Revenue)
    seen_appt_ids = set()
    for appt in completed_appts_no_inv_qs:
        if appt.id in seen_appt_ids:
            continue
        seen_appt_ids.add(appt.id)

        item_dt = datetime.datetime.combine(
            appt.date,
            appt.start_time or datetime.time(12, 0),
            tzinfo=tz
        )
        if not (start_dt <= item_dt <= end_dt):
            continue

        appt_amt = appt.total_amount or Decimal('0.00')
        b = find_bucket(item_dt)
        if b:
            b['revenue'] += appt_amt

        salon_services_rev += appt_amt

    # 10. Completed Booking Counts
    for appt in completed_appts_all_qs:
        item_dt = datetime.datetime.combine(
            appt.date,
            appt.start_time or datetime.time(12, 0),
            tzinfo=tz
        )
        if not (start_dt <= item_dt <= end_dt):
            continue

        b = find_bucket(item_dt)
        if b:
            b['appointments'] += 1
            b['bookings'] += 1
            b['completed_bookings'] += 1

    # 11. Format & Mathematical Consistency Check
    period_total_dec = sum(b['revenue'] for b in buckets)
    period_total_float = round(float(period_total_dec), 2)

    serv_float = round(float(salon_services_rev), 2)
    prod_float = round(float(retail_products_rev), 2)
    pack_float = round(float(packages_offers_rev), 2)

    # Reconcile category rounding to guarantee exact equality with period_total
    cat_diff = round(period_total_float - (serv_float + prod_float + pack_float), 2)
    if cat_diff != 0.0:
        serv_float = round(serv_float + cat_diff, 2)

    total_completed_bookings = sum(b['appointments'] for b in buckets)

    # Clean bucket objects and reconcile bucket rounding
    clean_buckets = []
    bucket_sum = 0.0
    for b in buckets:
        rev = round(float(b['revenue']), 2)
        bucket_sum += rev
        item = {k: v for k, v in b.items() if not k.startswith('_')}
        item['revenue'] = rev
        clean_buckets.append(item)

    diff = round(period_total_float - bucket_sum, 2)
    if diff != 0.0 and clean_buckets:
        clean_buckets[-1]['revenue'] = round(clean_buckets[-1]['revenue'] + diff, 2)
        period_total_float = round(sum(b['revenue'] for b in clean_buckets), 2)

    return {
        'period': selected_mode,
        'mode': selected_mode,
        'interval': interval_label,
        'start_date': start_dt.isoformat(),
        'end_date': end_dt.isoformat(),
        'start_date_iso': start_date.isoformat(),
        'end_date_iso': end_date.isoformat(),
        'timezone': tz_str,
        'period_total': period_total_float,
        'total_revenue': period_total_float,
        'completed_bookings': total_completed_bookings,
        'total_bookings': total_completed_bookings,
        'category_totals': {
            'salon_services': serv_float,
            'retail_products': prod_float,
            'packages_and_offers': pack_float,
            'services': serv_float,
            'products': prod_float,
            'packages': pack_float,
        },
        'categories': {
            'salon_services': serv_float,
            'retail_products': prod_float,
            'packages_and_offers': pack_float,
        },
        'buckets': clean_buckets,
        'chart': clean_buckets,
        'revenue_chart': clean_buckets,
        'revenue_graph': clean_buckets,
    }
