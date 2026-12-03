"""activities that do things"""

from dataclasses import dataclass, field
from typing import List
from urllib.parse import urlparse

from django.apps import apps
from django.core.exceptions import PermissionDenied

from .base_activity import (
    ActivityObject,
    ActivitySerializerError,
    Signature,
    resolve_remote_id,
)
from .ordered_collection import CollectionItem
from bookwyrm.settings import DOMAIN


@dataclass(init=False)
class Verb(ActivityObject):
    """generic fields for activities"""

    actor: str
    object: ActivityObject

    def action(self, allow_external_connections: bool = True):
        """usually we just want to update and save"""
        # self.object may return None if the object is invalid in an expected way
        # ie, Question type
        if self.object:
            self.object.to_model(allow_external_connections=allow_external_connections)

    def raise_is_not_owner(self):
        """Is the actor permitted to perform this action"""
        # the sender can't be yourself, so this is rejected
        if is_local_instance(self.actor):
            raise PermissionDenied()
        # more particular rules are implemented per verb


def is_local_instance(actor):
    """Is the call coming from inside the house"""
    sender_instance = urlparse(actor).hostname
    return sender_instance == DOMAIN


def same_sender_and_object(actor, ap_object):
    """Is the object in question from the same host as the actor"""
    sender_instance = urlparse(actor).hostname

    object_id = ap_object if isinstance(ap_object, str) else ap_object.id
    object_instance = urlparse(object_id).hostname
    return sender_instance == object_instance


def same_sender_and_object_actor(actor, ap_object):
    """Is the object in question from the same host as the actor"""
    sender_instance = urlparse(actor).hostname
    try:
        object_instance = urlparse(ap_object.actor).hostname
    except AttributeError as err:
        raise PermissionDenied() from err
    return sender_instance == object_instance


@dataclass(init=False)
class Create(Verb):
    """Create activity"""

    to: List[str]
    cc: List[str] = field(default_factory=lambda: [])
    signature: Signature = None
    type: str = "Create"

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only create your own content, so the sender must match the object
        if not same_sender_and_object(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Delete(Verb):
    """Create activity"""

    to: List[str] = field(default_factory=lambda: [])
    cc: List[str] = field(default_factory=lambda: [])
    type: str = "Delete"

    def action(self, allow_external_connections: bool = True):
        """find and delete the activity object"""
        if not self.object:
            return

        if isinstance(self.object, str):
            # Deleted users are passed as strings. Not wild about this fix
            model = apps.get_model("bookwyrm.User")
            obj = model.find_existing_by_remote_id(self.object)
        else:
            obj = self.object.to_model(
                save=False,
                allow_create=False,
                allow_external_connections=allow_external_connections,
            )

        if obj:
            obj.delete()
        # if we can't find it, we don't need to delete it because we don't have it

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only delete your own content, so the sender must match the object
        if not same_sender_and_object(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Update(Verb):
    """Update activity"""

    to: List[str]
    type: str = "Update"

    def action(self, allow_external_connections: bool = True):
        """update a model instance from the dataclass"""
        if not self.object:
            return
        self.object.to_model(
            allow_create=False, allow_external_connections=allow_external_connections
        )

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only update your own content, so the sender must match the object
        if not same_sender_and_object(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Undo(Verb):
    """Undo an activity"""

    type: str = "Undo"

    def action(self, allow_external_connections: bool = True):
        """find and remove the activity object"""
        if isinstance(self.object, str):
            # it may be that something should be done with these, but idk what
            # this seems just to be coming from pleroma
            return

        # this is so hacky but it does make it work....
        # (because you Reject a request and Undo a follow
        model = None
        if self.object.type == "Follow":
            model = apps.get_model("bookwyrm.UserFollows")
            obj = self.object.to_model(
                model=model,
                save=False,
                allow_create=False,
                allow_external_connections=allow_external_connections,
            )
            if not obj:
                # this could be a follow request not a follow proper
                model = apps.get_model("bookwyrm.UserFollowRequest")
                obj = self.object.to_model(
                    model=model,
                    save=False,
                    allow_create=False,
                    allow_external_connections=allow_external_connections,
                )
        else:
            obj = self.object.to_model(
                model=model,
                save=False,
                allow_create=False,
                allow_external_connections=allow_external_connections,
            )
        if not obj:
            # if we don't have the object, we can't undo it. happens a lot with boosts
            return
        obj.delete()

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only undo your own content, so the sender must match the object
        if not same_sender_and_object(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Follow(Verb):
    """Follow activity"""

    object: str
    type: str = "Follow"

    def action(self, allow_external_connections: bool = True):
        """relationship save"""
        self.to_model(allow_external_connections=allow_external_connections)


@dataclass(init=False)
class Block(Verb):
    """Block activity"""

    object: str
    type: str = "Block"

    def action(self, allow_external_connections: bool = True):
        """relationship save"""
        self.to_model(allow_external_connections=allow_external_connections)


@dataclass(init=False)
class Accept(Verb):
    """Accept activity"""

    object: Follow
    type: str = "Accept"

    def action(self, allow_external_connections: bool = True):
        """accept a request"""
        obj = self.object.to_model(save=False, allow_create=True)
        obj.accept()


@dataclass(init=False)
class Reject(Verb):
    """Reject activity"""

    object: Follow
    type: str = "Reject"

    def action(self, allow_external_connections: bool = True):
        """reject a follow or follow request"""

        for model_name in ["UserFollowRequest", "UserFollows", None]:
            model = apps.get_model(f"bookwyrm.{model_name}") if model_name else None
            if obj := self.object.to_model(
                model=model,
                save=False,
                allow_create=False,
                allow_external_connections=allow_external_connections,
            ):
                # Reject the first model that can be built.
                obj.reject()
                break


@dataclass(init=False)
class Add(Verb):
    """Add activity"""

    target: ActivityObject
    object: CollectionItem
    type: str = "Add"

    def action(self, allow_external_connections: bool = True):
        """figure out the target to assign the item to a collection"""
        target = resolve_remote_id(self.target)
        item = self.object.to_model(save=False)
        setattr(item, item.collection_field, target)
        item.save()

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only add your own content, so the sender must match
        if not same_sender_and_object_actor(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Remove(Add):
    """Remove activity"""

    type: str = "Remove"

    def action(self, allow_external_connections: bool = True):
        """find and remove the activity object"""
        obj = self.object.to_model(save=False, allow_create=False)
        if obj:
            obj.delete()

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only remove your own content, so the sender must match
        if not same_sender_and_object_actor(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Like(Verb):
    """a user faving an object"""

    object: str
    type: str = "Like"

    def action(self, allow_external_connections: bool = True):
        """like"""
        self.to_model(allow_external_connections=allow_external_connections)


@dataclass(init=False)
class Announce(Verb):
    """boosting a status"""

    published: str
    to: List[str] = field(default_factory=lambda: [])
    cc: List[str] = field(default_factory=lambda: [])
    object: str
    type: str = "Announce"

    def action(self, allow_external_connections: bool = True):
        """boost"""
        self.to_model(allow_external_connections=allow_external_connections)


@dataclass(init=False)
class Move(Verb):
    """a user moving an object"""

    object: str
    type: str = "Move"
    origin: str = None
    target: str = None

    def action(self, allow_external_connections: bool = True):
        """move"""

        object_is_user = resolve_remote_id(remote_id=self.object, model="User")

        if object_is_user:
            model = apps.get_model("bookwyrm.MoveUser")

            self.to_model(
                model=model,
                save=True,
                allow_external_connections=allow_external_connections,
            )
        else:
            # we might do something with this to move other objects at some point
            pass

    def raise_is_not_owner(self):
        super().raise_is_not_owner()

        # you can only move your own content, so the sender must match the object
        if not same_sender_and_object(self.actor, self.object):
            raise PermissionDenied()


@dataclass(init=False)
class Flag(Verb):
    """Report a user to their home server"""

    to: str = None
    object: List[str] = None
    links: List[str] = None
    type: str = "Flag"
    content: str = None

    def action(self, allow_external_connections: bool = True):
        """Create the report and attach reported statuses"""
        report = self.to_model()
        # go through "objects" and figure out what they are
        for obj in self.object:
            # what type of obj is it?
            try:
                item = resolve_remote_id(
                    remote_id=obj,
                    save=False,
                    model="Status",
                )
            except ActivitySerializerError:
                try:
                    # Mastodon includes the user in the object
                    item = resolve_remote_id(
                        remote_id=obj,
                        save=False,
                        model="User",
                    )
                except ActivitySerializerError:
                    # ¯\_(ツ)_/¯
                    continue

            # fix incoming Mastodon objects
            if hasattr(item, "username"):
                if not report.reported_user:
                    report.reported_user = item
                continue

            report.statuses.add(item)
        report.save()
