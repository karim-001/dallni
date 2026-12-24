def notifications(request):
    """عدد الإشعارات اللي لسه ما اتقرتش، للجرس اللي في الهيدر."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    from shops.models import Notification

    return {"unread_notifications": Notification.objects.filter(recipient=user, is_read=False).exclude(actor__is_active=False).count()}
