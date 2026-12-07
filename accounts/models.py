"""Student accounts and magic-link sign-in tables."""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, **extra_fields):
        # Students only sign in by link, so no usable password.
        if not email:
            raise ValueError("An email address is required")
        user = self.model(email=email.strip().lower(), **extra_fields)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        # For `manage.py createsuperuser`.
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        user = self.create_user(email, **extra_fields)
        if password:
            user.set_password(password)
            user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """Created on first sign-in. PermissionsMixin is here so an admin site can be added later."""

    email = models.EmailField(unique=True, max_length=254)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)  # (works with tests' frozen_time)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class LoginToken(models.Model):
    """One sign-in link. Only the token's SHA-256 hash is stored."""

    email = models.EmailField(max_length=254, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)


class LinkRequest(models.Model):
    """Rate-limit log, kept 24 hours. Email and IP are stored as keyed hashes, not plain text."""

    email_digest = models.CharField(max_length=64)
    ip_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["email_digest", "created_at"]),
            models.Index(fields=["ip_digest", "created_at"]),
        ]
