from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('register/', views.phone_login, name='register'),
    path('login/', views.phone_login, name='login'),
    path('login/verify/', views.phone_verify, name='phone_verify'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('premium/', views.premium, name='premium'),
    path('analytics/', views.analytics_overview, name='analytics_overview'),
    path('premium/activate/', views.activate_demo_premium, name='activate_demo_premium'),
    path('premium/cancel-auto-renew/', views.cancel_auto_renew, name='cancel_auto_renew'),
    path('dashboard/qr-codes/', views.qr_library, name='qr_library'),
    path('dashboard/pages/new/', views.create_page, name='create_page'),
    path('dashboard/studio/new/', views.create_studio_page, name='create_studio_page'),
    path('dashboard/studio/activate-qr/', views.activate_studio_qr, name='activate_studio_qr'),
    path('dashboard/pages/new/generate-qr/', views.create_new_qr_page, name='create_new_qr_page'),
    path('dashboard/pages/new/type/', views.select_page_type, name='select_page_type'),
    path('dashboard/pages/new/<str:page_type>/confirm/', views.confirm_page_type, name='confirm_page_type'),
    path('dashboard/pages/new/<str:page_type>/', views.create_typed_page, name='create_typed_page'),
    path('dashboard/pages/<int:page_id>/edit/', views.edit_page, name='edit_page'),
    path('dashboard/pages/<int:page_id>/studio/', views.studio_editor, name='studio_editor'),
    path('dashboard/pages/<int:page_id>/studio/save/', views.studio_save, name='studio_save'),
    path('dashboard/pages/<int:page_id>/studio/publish/', views.studio_publish, name='studio_publish'),
    path('dashboard/pages/<int:page_id>/studio/blocks/<int:block_id>/image/', views.studio_upload_image, name='studio_upload_image'),
    path('dashboard/pages/<int:page_id>/studio/preview/', views.studio_preview, name='studio_preview'),
    path('dashboard/pages/<int:page_id>/analytics/', views.page_analytics, name='page_analytics'),
    path('dashboard/pages/<int:page_id>/deactivate/', views.deactivate_page, name='deactivate_page'),
    path('dashboard/pages/<int:page_id>/delete/', views.delete_page, name='delete_page'),
    path('dashboard/pages/<int:page_id>/qr/', views.qr_code, name='qr_code'),
    path('dashboard/pages/<int:page_id>/qr/manage/', views.manage_qr_code, name='manage_qr_code'),
    path('dashboard/pages/<int:page_id>/qr/download/', views.download_qr_code, name='download_qr_code'),
    path('dashboard/pages/<int:page_id>/qr/print/', views.print_qr_code, name='print_qr_code'),
    path('p/<str:slug>/', views.open_page, name='open_page'),
]
