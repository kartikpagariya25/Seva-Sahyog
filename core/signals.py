from django.db.models.signals import m2m_changed
from django.dispatch import receiver

from core import roles
from core.models import User


@receiver(m2m_changed, sender=User.groups.through)
def sync_staff_flags(sender, instance, action, **kwargs):
    if not isinstance(instance, User) or action not in ("post_add", "post_remove", "post_clear"):
        return
    names = set(instance.groups.values_list("name", flat=True))
    master = roles.MASTER_ADMIN in names
    staff = master or bool(names & set(roles.STAFF_ROLES))
    User.objects.filter(pk=instance.pk).update(is_staff=staff or instance.is_superuser)
    instance.is_staff = staff or instance.is_superuser
    instance.__dict__.pop("_role_names", None)
