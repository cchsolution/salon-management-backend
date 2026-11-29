from django.urls import path
from apps.analytics.views import (
    dashboard_metrics_view,
    export_csv_report_view,
    revenue_graph_view
)

urlpatterns = [
    path('metrics/', dashboard_metrics_view, name='analytics-metrics'),
    path('revenue-graph/', revenue_graph_view, name='analytics-revenue-graph'),
    path('revenue/', revenue_graph_view, name='analytics-revenue'),
    path('graph/', revenue_graph_view, name='analytics-graph'),
    path('export/', export_csv_report_view, name='analytics-export'),
]
