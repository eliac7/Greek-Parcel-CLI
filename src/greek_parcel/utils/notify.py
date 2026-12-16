def send_notification(title: str, message: str):
    """Send a desktop notification, falling back to stdout."""
    try:
        from plyer import notification

        notification.notify(
            title=title,
            message=message,
            app_name="Greek Parcel CLI",
            timeout=10,
        )
    except Exception as e:
        print(f"\n[!] Notification failed: {e}")
        print(f"[*] {title}: {message}")
