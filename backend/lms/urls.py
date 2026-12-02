from django.urls import path
from . import views
from . import service_views
from . import trainer_views
from . import admin_views
from . import client_views
from . import people_views
from . import referral_admin_views
from . import learning_materials_views
from . import coach_content_views
from . import contract_views
from . import client_referral_views
from . import meeting_views
from . import media_control_views
from . import trainer_meeting_views
from . import trainer_media_control_views
from . import payment_views

urlpatterns = [
    path("admin/clients/", views.AdminClientsView.as_view(), name="admin-clients"),
    path("admin/services/", views.AdminServicesView.as_view(), name="admin-services"),
    path(
        "admin/trainers/",
        admin_views.AdminTrainersView.as_view(),
        name="admin-trainers",
    ),
    path(
        "admin/serviceDetails/<service_uuid>/",
        views.AdminServiceDetailView.as_view(),
        name="admin-service-detail",
    ),
    path(
        "admin/editService/<service_uuid>/",
        views.EditServiceView.as_view(),
        name="edit-service",
    ),
    path("admin/ebooks/", views.AdminEbooksView.as_view(), name="admin-ebooks"),
    path("admin/ebook/add/", views.AddEbookView.as_view(), name="add-ebook"),
    path(
        "admin/ebook/<ebook_id>/",
        views.AdminEbookDetailView.as_view(),
        name="admin-ebook-detail",
    ),
    path(
        "admin/service-file/<file_id>/",
        views.DeleteServiceFileView.as_view(),
        name="delete-service-file",
    ),
    path(
        "admin/delete-chapter/<chapter_id>/",
        views.DeleteChapterView.as_view(),
        name="delete-chapter",
    ),
    path(
        "admin/ebook/edit/<ebook_id>/",
        views.EditEbookView.as_view(),
        name="admin-edit-ebook",
    ),
    path(
        "admin/ebook/history/<ebook_uuid>/",
        views.EbookPurchaseHistoryView.as_view(),
        name="ebook-purchase-history",
    ),
    path(
        "admin/ebook/toggle-status/<ebook_uuid>/",
        views.ToggleEbookStatusView.as_view(),
        name="toggle-ebook-status",
    ),
    path(
        "admin/ebook-series/",
        views.AdminEbookSeriesView.as_view(),
        name="admin-ebook-series",
    ),
    path(
        "admin/series/",
        admin_views.AdminEbookSeriesCreateView.as_view(),
        name="admin-ebook-series-create",
    ),
    path(
        "admin/series-list/",
        admin_views.AdminEbookSeriesListView.as_view(),
        name="admin-ebook-series-list",
    ),
    # Add specific URL pattern for series list
    path(
        "admin/series/",
        admin_views.AdminEbookSeriesListView.as_view(),
        name="admin-ebook-series-list-alt",
    ),
    # Unique endpoint with a very specific path
    path(
        "admin/ebook-series-get-all/",
        admin_views.AdminEbookSeriesListView.as_view(),
        name="admin-ebook-series-get-all",
    ),
    path(
        "admin/series/<series_id>/",
        admin_views.AdminEbookSeriesUpdateView.as_view(),
        name="admin-ebook-series-update",
    ),
    path("admin/blogs/", views.AdminBlogsView.as_view(), name="admin-blogs"),
    path("admin/blog/add/", views.AddBlogView.as_view(), name="add-blog"),
    path(
        "admin/blog/edit/<blog_uuid>/",
        views.EditBlogView.as_view(),
        name="edit-blog",
    ),
    path(
        "admin/blog/<blog_uuid>/",
        views.AdminBlogDetailView.as_view(),
        name="admin-blog-detail",
    ),
    path(
        "admin/blog/toggle-status/<blog_uuid>/",
        views.ToggleBlogStatusView.as_view(),
        name="toggle-blog-status",
    ),
    path(
        "admin/newsletters/",
        views.AdminNewslettersView.as_view(),
        name="admin-newsletters",
    ),
    path(
        "admin/newsletter/add/",
        views.AddNewsletterView.as_view(),
        name="add-newsletter",
    ),
    path(
        "admin/newsletter/edit/<newsletter_uuid>/",
        views.EditNewsletterView.as_view(),
        name="edit-newsletter",
    ),
    path(
        "admin/newsletter/toggle-status/<newsletter_uuid>/",
        views.ToggleNewsletterStatusView.as_view(),
        name="toggle-newsletter-status",
    ),
    path(
        "admin/newsletter/<newsletter_uuid>/",
        views.AdminNewsletterDetailView.as_view(),
        name="admin-newsletter-detail",
    ),
    path("staff/client-referrals/", client_referral_views.StaffClientReferralsView.as_view(), name="staff-client-referrals"),
    path("staff/client-referrals/<int:referral_id>/", client_referral_views.StaffClientReferralDetailView.as_view(), name="staff-client-referral-detail"),
    path("coach/programs/", coach_content_views.CoachProgramsView.as_view(), name="coach-programs"),
    path("coach/programs/<int:service_id>/", coach_content_views.CoachProgramDetailView.as_view(), name="coach-program-detail"),
    path("coach/programs/<int:service_id>/restore/", coach_content_views.CoachProgramRestoreView.as_view(), name="coach-program-restore"),
    path("coach/programs/<int:service_id>/sessions/", coach_content_views.CoachSessionsView.as_view(), name="coach-program-sessions"),
    path("coach/programs/<int:service_id>/files/", coach_content_views.CoachProgramFilesView.as_view(), name="coach-program-files"),
    path("coach/sessions/<int:chapter_id>/", coach_content_views.CoachSessionDetailView.as_view(), name="coach-session-detail"),
    path("coach/sessions/<int:chapter_id>/files/", coach_content_views.CoachSessionFilesView.as_view(), name="coach-session-files"),
    path("coach/session-files/<int:file_id>/", coach_content_views.CoachSessionFileDetailView.as_view(), name="coach-session-file-detail"),
    path("coach/program-files/<int:file_id>/", coach_content_views.CoachProgramFileDetailView.as_view(), name="coach-program-file-detail"),
    path(
        "programs/<int:service_id>/learning-materials/",
        learning_materials_views.ProgramLearningMaterialsView.as_view(),
        name="program-learning-materials",
    ),
    path(
        "admin/referrals/",
        referral_admin_views.AdminReferralsView.as_view(),
        name="admin-referrals",
    ),
    path(
        "admin/referral-partners/",
        referral_admin_views.AdminReferralPartnersView.as_view(),
        name="admin-referral-partners",
    ),
    path(
        "admin/referral-partners/<int:partner_id>/",
        referral_admin_views.AdminReferralPartnerDetailView.as_view(),
        name="admin-referral-partner-detail",
    ),
    path(
        "admin/client-referrals/",
        referral_admin_views.AdminClientReferralsView.as_view(),
        name="admin-client-referrals",
    ),
    path(
        "admin/referral-fees/<int:fee_id>/status/",
        referral_admin_views.AdminReferralFeeStatusView.as_view(),
        name="admin-referral-fee-status",
    ),
    # Program sales contracts (coaches/admin manage; sales download + send)
    path("program-contracts/", contract_views.ProgramContractsView.as_view(), name="program-contracts"),
    path("program-contracts/recipients/", contract_views.ProgramContractRecipientsView.as_view(), name="program-contract-recipients"),
    path("program-contracts/<int:contract_id>/", contract_views.ProgramContractDetailView.as_view(), name="program-contract-detail"),
    path("program-contracts/<int:contract_id>/download/", contract_views.ProgramContractDownloadView.as_view(), name="program-contract-download"),
    path("program-contracts/<int:contract_id>/send/", contract_views.ProgramContractSendView.as_view(), name="program-contract-send"),
    path(
        "admin/referral-fees/<int:fee_id>/",
        referral_admin_views.AdminReferralFeeDetailView.as_view(),
        name="admin-referral-fee-detail",
    ),
    path(
        "admin/referrals/page-text/",
        referral_admin_views.AdminReferralPageTextView.as_view(),
        name="admin-referral-page-text",
    ),
    # Client-facing APIs
    path("ebooks/all/", views.EbooksListView.as_view(), name="ebooks-all"),
    path(
        "ebook/series/<series_uuid>/",
        views.EbookSeriesView.as_view(),
        name="ebook-series",
    ),
    path(
        "ebook/details/<ebook_uuid>/",
        views.EbookDetailView.as_view(),
        name="ebook-details",
    ),
    path(
        "client/cart/add/<ebook_uuid>/",
        views.AddToCartView.as_view(),
        name="add-to-cart",
    ),
    path("client/cart/", views.CartView.as_view(), name="client-cart"),
    path(
        "client/newsletters/",
        views.ClientNewslettersView.as_view(),
        name="client-newsletters",
    ),
    path(
        "client/newsletter/<newsletter_uuid>/",
        views.ClientNewsletterDetailView.as_view(),
        name="client-newsletter-detail",
    ),
    path(
        "client/newsletters/<str:newsletter_id>/download/",
        views.ClientNewsletterDownloadView.as_view(),
        name="client-newsletter-download",
    ),
    path(
        "client/newsletters/<str:newsletter_id>/view/",
        views.ClientNewsletterViewFileView.as_view(),
        name="client-newsletter-view",
    ),
    path(
        "public/ebooks/<str:ebook_id>/cover/",
        views.PublicEbookCoverView.as_view(),
        name="public-ebook-cover",
    ),
    path(
        "public/newsletters/<str:newsletter_id>/thumbnail/",
        views.PublicNewsletterThumbnailView.as_view(),
        name="public-newsletter-thumbnail",
    ),
    # Authenticated download endpoints (no signed token required)
    path(
        "ebook/download/<str:ebook_id>/",
        views.EbookDownloadView.as_view(),
        name="ebook-download",
    ),
    path(
        "newsletter/download/<str:newsletter_id>/",
        views.NewsletterDownloadView.as_view(),
        name="newsletter-download",
    ),
    path("client/blogs/", views.ClientBlogsView.as_view(), name="client-blogs"),
    path(
        "client/blog/<slug:blog_slug>/",
        views.ClientBlogDetailView.as_view(),
        name="client-blog-detail",
    ),
    path(
        "client/programs/", views.ClientProgramsView.as_view(), name="client-programs"
    ),

        # Schedule appointment endpoint
        path("client/scheduleCall/", views.ScheduleAppointmentView.as_view(), name="schedule-appointment"),
    path(
        "client/overview/",
        client_views.ClientOverviewView.as_view(),
        name="client-overview",
    ),
    path(
        "client/enrolled-programs/",
        client_views.ClientProgramsListView.as_view(),
        name="client-enrolled-programs",
    ),
    path(
        "client/serviceDetails/<service_id>/",
        client_views.ClientServiceDetailView.as_view(),
        name="client-service-details",
    ),
    path(
        "client/uploadFile/<service_id>/",
        client_views.ClientFileUploadView.as_view(),
        name="client-file-upload",
    ),
    path(
        "client/ebooks/",
        client_views.ClientEbooksListView.as_view(),
        name="client-purchased-ebooks",
    ),
    path(
        "client/ebooks/<str:ebook_id>/download/",
        client_views.ClientEbookDownloadView.as_view(),
        name="client-ebook-download",
    ),
    path(
        "client/calendar/",
        client_views.ClientCalendarView.as_view(),
        name="client-calendar",
    ),
    path(
        "client/scheduleMeeting/<service_id>/",
        client_views.ClientScheduleMeetingView.as_view(),
        name="client-schedule-meeting",
    ),
    path(
        "client/schedule/<service_id>/",
        client_views.ClientTrainerScheduleView.as_view(),
        name="client-trainer-schedule",
    ),
    path(
        "client/onboarding/progress/",
        client_views.ClientOnboardingProgressView.as_view(),
        name="client-onboarding-progress",
    ),
    path(
        "client/onboarding/questionnaire/progress/",
        client_views.ClientQuestionnaireProgressView.as_view(),
        name="client-questionnaire-progress",
    ),
    path(
        "client/onboarding/",
        client_views.ClientOnboardingView.as_view(),
        name="client-onboarding",
    ),
    path(
        "client/assessments/",
        client_views.ClientAssessmentsView.as_view(),
        name="client-assessments",
    ),
    path(
        "client/chapter-progress/<chapter_id>/progress/<progress>/",
        views.UpdateChapterProgressView.as_view(),
        name="update-chapter-progress",
    ),
    path(
        "sales/recreatePassword/<user_uuid>/",
        views.RecreatePasswordView.as_view(),
        name="recreate-password",
    ),
    path(
        "sales/schedule-meeting/",
        views.SalesScheduleMeetingView.as_view(),
        name="sales-schedule-meeting",
    ),
    path(
        "sales/enroll-program/",
        views.SalesEnrollProgramView.as_view(),
        name="sales-enroll-program",
    ),
    path(
        "sales/assign-trainer/",
        views.SalesAssignTrainerView.as_view(),
        name="sales-assign-trainer",
    ),
    path(
        "sales/programs/",
        views.SalesProgramsView.as_view(),
        name="sales-programs",
    ),
    # Trainer API endpoints
    path(
        "trainer/dashboard/",
        trainer_views.TrainerDashboardView.as_view(),
        name="trainer-dashboard",
    ),
    path(
        "trainer/programs/<service_id>/resources/",
        trainer_views.TrainerProgramResourcesView.as_view(),
        name="trainer-program-resources",
    ),
    path(
        "trainer/clients/",
        trainer_views.TrainerClientsView.as_view(),
        name="trainer-clients",
    ),
    path(
        "trainer/clients/<int:client_id>/",
        trainer_views.TrainerClientDetailView.as_view(),
        name="trainer-client-detail",
    ),
    path(
        "trainer/clients/<int:client_id>/assessments/",
        trainer_views.TrainerClientAssessmentView.as_view(),
        name="trainer-client-assessments",
    ),
    path(
        "trainer/calendar/",
        trainer_views.TrainerCalendarView.as_view(),
        name="trainer-calendar",
    ),
    # Public API endpoints for people and ebooks
    path(
        "people/ebooks/",
        people_views.PeopleEbooksView.as_view(),
        name="people-ebooks",
    ),
    path(
        "people/series/ebooks/<str:series_id>/",
        people_views.PeopleEbooksBySeriesView.as_view(),
        name="people-series-ebooks",
    ),
    path(
        "people/ebook/<str:ebook_id>/",
        people_views.PeopleEbookDetailView.as_view(),
        name="people-ebook-detail",
    ),
    path(
        "people/checkout/",
        people_views.PeopleCheckoutView.as_view(),
        name="people-checkout",
    ),
    path(
        "people/ebook-download/<uuid:download_token>/",
        people_views.PeopleEbookEmailDownloadView.as_view(),
        name="people-ebook-email-download",
    ),
    path(
        "people/programs/",
        people_views.PeopleProgramsView.as_view(),
        name="people-programs",
    ),
    path(
        "people/service/<str:service_id>/",
        people_views.PeopleServiceDetailView.as_view(),
        name="people-service-detail",
    ),
    # Stripe Payment API endpoints
    path(
        "people/create-payment-intent/",
        payment_views.CreatePaymentIntentView.as_view(),
        name="create-payment-intent",
    ),
    path(
        "people/confirm-payment/",
        payment_views.ConfirmPaymentView.as_view(),
        name="confirm-payment",
    ),
    path(
        "people/payment-history/",
        payment_views.PaymentHistoryView.as_view(),
        name="payment-history",
    ),
    path(
        "people/orders/<uuid:order_id>/",
        payment_views.OrderDetailView.as_view(),
        name="order-detail",
    ),
    # Service management API endpoints
    path(
        "admin/service/add/",
        service_views.ServiceCreateView.as_view(),
        name="service-create",
    ),
    path(
        "admin/service/update-status/<uuid:service_id>/",
        service_views.ServiceStatusUpdateView.as_view(),
        name="service-update-status",
    ),
    path(
        "services/<uuid:service_id>/",
        service_views.ServiceEnhancedDetailView.as_view(),
        name="service-enhanced-detail",
    ),
    path(
        "services/<uuid:service_id>/chapters/",
        service_views.ChapterManageView.as_view(),
        name="chapter-list-create",
    ),
    path(
        "services/<uuid:service_id>/chapters/<uuid:chapter_id>/",
        service_views.ChapterManageView.as_view(),
        name="chapter-detail",
    ),
    path(
        "chapters/<uuid:chapter_id>/files/",
        service_views.ChapterFileManageView.as_view(),
        name="chapter-file-create",
    ),
    path(
        "chapters/<uuid:chapter_id>/files/<uuid:file_id>/",
        service_views.ChapterFileManageView.as_view(),
        name="chapter-file-detail",
    ),
    # Video Call Meeting API endpoints
    path(
        "client/meeting/<meeting_id>/",
        meeting_views.MeetingDetailView.as_view(),
        name="meeting-detail",
    ),
    path(
        "client/meeting/<meeting_id>/initiate/",
        meeting_views.InitiateMeetingView.as_view(),
        name="meeting-initiate",
    ),
    path(
        "client/meeting/<meeting_id>/join/",
        meeting_views.JoinMeetingView.as_view(),
        name="meeting-join",
    ),
    path(
        "client/meeting/<meeting_id>/leave/",
        meeting_views.LeaveMeetingView.as_view(),
        name="meeting-leave",
    ),
    path(
        "client/meeting/<meeting_id>/close/",
        meeting_views.CloseMeetingView.as_view(),
        name="meeting-close",
    ),
    path(
        "client/meeting/<meeting_id>/room-url/",
        meeting_views.GetRoomUrlView.as_view(),
        name="meeting-room-url",
    ),
    path(
        "client/meeting/<meeting_id>/participants/",
        media_control_views.MeetingParticipantsView.as_view(),
        name="meeting-participants",
    ),
    path(
        "client/meeting/<meeting_id>/events/",
        media_control_views.MeetingEventsView.as_view(),
        name="meeting-events",
    ),
    # Media Control API endpoints
    path(
        "client/meeting/<meeting_id>/media/audio/",
        media_control_views.ToggleAudioView.as_view(),
        name="meeting-toggle-audio",
    ),
    path(
        "client/meeting/<meeting_id>/media/video/",
        media_control_views.ToggleVideoView.as_view(),
        name="meeting-toggle-video",
    ),
    path(
        "client/meeting/<meeting_id>/spotlight/",
        media_control_views.SetSpotlightView.as_view(),
        name="meeting-set-spotlight",
    ),
    # Trainer API endpoints for video meetings
    path(
        "trainer/meeting/<meeting_id>/",
        trainer_meeting_views.TrainerMeetingDetailView.as_view(),
        name="trainer-meeting-detail",
    ),
    path(
        "trainer/meeting/<meeting_id>/initiate/",
        trainer_meeting_views.TrainerInitiateMeetingView.as_view(),
        name="trainer-meeting-initiate",
    ),
    path(
        "trainer/meeting/<meeting_id>/join/",
        trainer_meeting_views.TrainerJoinMeetingView.as_view(),
        name="trainer-meeting-join",
    ),
    path(
        "trainer/meeting/<meeting_id>/leave/",
        trainer_meeting_views.TrainerLeaveMeetingView.as_view(),
        name="trainer-meeting-leave",
    ),
    path(
        "trainer/meeting/<meeting_id>/close/",
        trainer_meeting_views.TrainerCloseMeetingView.as_view(),
        name="trainer-meeting-close",
    ),
    path(
        "trainer/meeting/<meeting_id>/participants/",
        trainer_media_control_views.TrainerMeetingParticipantsView.as_view(),
        name="trainer-meeting-participants",
    ),
    path(
        "trainer/meeting/<meeting_id>/events/",
        trainer_media_control_views.TrainerMeetingEventsView.as_view(),
        name="trainer-meeting-events",
    ),
    path(
        "trainer/meeting/<meeting_id>/room-url/",
        trainer_meeting_views.TrainerGetRoomUrlView.as_view(),
        name="trainer-meeting-room-url",
    ),
    # Trainer Media Control API endpoints
    path(
        "trainer/meeting/<meeting_id>/media/audio/",
        trainer_media_control_views.TrainerToggleAudioView.as_view(),
        name="trainer-meeting-toggle-audio",
    ),
    path(
        "trainer/meeting/<meeting_id>/media/video/",
        trainer_media_control_views.TrainerToggleVideoView.as_view(),
        name="trainer-meeting-toggle-video",
    ),
    path(
        "trainer/meeting/<meeting_id>/spotlight/",
        trainer_media_control_views.TrainerSetSpotlightView.as_view(),
        name="trainer-meeting-set-spotlight",
    ),
    # Meeting Notes API endpoint
    path(
        "meeting-note/",
        meeting_views.MeetingNoteView.as_view(),
        name="meeting-note",
    ),
    path(
        "meeting-note/<int:meeting_id>/",
        meeting_views.MeetingNoteView.as_view(),
        name="get-meeting-note",
    ),
    path("sitemap/", views.SitemapAPIView.as_view(), name="sitemap-api"),
]
