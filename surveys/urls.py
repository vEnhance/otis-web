from django.urls import path

from . import views

urlpatterns = [
    path(r"<slug:survey_slug>/", views.survey_detail, name="survey-detail"),
    path(r"<slug:survey_slug>/submit/", views.survey_submit, name="survey-submit"),
    path(
        r"<slug:survey_slug>/grant/",
        views.survey_grant_achievements,
        name="survey-grant-achievements",
    ),
    path(
        r"<slug:survey_slug>/feedback/<uuid:token>/",
        views.gm_feedback_detail,
        name="survey-gm-feedback",
    ),
    path(
        r"<slug:survey_slug>/inbox/",
        views.GMFeedbackInbox.as_view(),
        name="survey-gm-feedback-inbox",
    ),
    path(
        r"<slug:survey_slug>/inbox/<int:feedback_pk>/",
        views.gm_feedback_respond,
        name="survey-gm-feedback-respond",
    ),
    path(
        r"<slug:survey_slug>/comments/",
        views.InstructorCommentInbox.as_view(),
        name="survey-instructor-comment-inbox",
    ),
    path(
        r"<slug:survey_slug>/comments/<int:comment_pk>/",
        views.instructor_comment_mark,
        name="survey-instructor-comment-mark",
    ),
    path(r"", views.survey_list, name="survey-list"),
]
