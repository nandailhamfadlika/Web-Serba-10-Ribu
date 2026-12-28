from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver


@receiver(user_logged_in)
def mark_staff_fresh_login(sender, request, user, **kwargs):
    """
    Marks the session so the next authenticated HTML GET sets the per-tab
    sessionStorage marker for per-device clean session enforcement.
    """
    if request is not None and hasattr(request, 'session'):
        request.session['staff_fresh_login'] = True
