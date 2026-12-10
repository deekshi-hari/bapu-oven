"""Serializers shared by every app: warnings in replies, CSV upload and import report."""

from rest_framework import serializers


class WarningSerializer(serializers.Serializer):
    """A non-blocking warning in a reply's `warnings` list.

    Read-only fields (all): code, message, details.
    """

    code = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)
    details = serializers.DictField(read_only=True)


class WarningsReplyMixin:
    """For write serializers whose service returns (object, warnings).

    The reply is the object rendered with `reply_serializer_class` plus a
    `warnings` list (empty when there is nothing to warn about). Subclasses
    set `self.warnings` in create()/update().
    """

    reply_serializer_class = None

    def to_representation(self, instance):
        """The saved object in its full form, plus `warnings`."""
        data = self.reply_serializer_class(instance, context=self.context).data
        data["warnings"] = getattr(self, "warnings", [])
        return data


class CsvImportSerializer(serializers.Serializer):
    """Upload for a CSV import (multipart/form-data).

    Writable fields:
        file     - the CSV file (UTF-8, comma or semicolon separated; ≤ 2 MB, ≤ 5,000 rows).
        dry_run  - default true: check and report only, save nothing.
    Read-only fields: none (the reply is an ImportReportSerializer).
    """

    file = serializers.FileField()
    dry_run = serializers.BooleanField(default=True)


class ImportRowSerializer(serializers.Serializer):
    """One row of an import report. Read-only fields (all):
    line (file line, header = 1), action (create / update / unchanged / error),
    code, name, notes, errors ({"column": ["message"]}, only for errors)."""

    line = serializers.IntegerField(read_only=True)
    action = serializers.ChoiceField(
        choices=["create", "update", "unchanged", "error"], read_only=True
    )
    code = serializers.CharField(read_only=True, allow_null=True)
    name = serializers.CharField(read_only=True, allow_null=True)
    notes = serializers.ListField(child=serializers.CharField(), read_only=True)
    errors = serializers.DictField(read_only=True, required=False)


class ImportSummarySerializer(serializers.Serializer):
    """Counts of an import. Read-only fields (all): rows, create, update, unchanged, errors."""

    rows = serializers.IntegerField(read_only=True)
    create = serializers.IntegerField(read_only=True)
    update = serializers.IntegerField(read_only=True)
    unchanged = serializers.IntegerField(read_only=True)
    errors = serializers.IntegerField(read_only=True)


class ImportReportSerializer(serializers.Serializer):
    """Result of a CSV import. Read-only fields (all):
    dry_run, valid (no row has errors), summary, rows."""

    dry_run = serializers.BooleanField(read_only=True)
    valid = serializers.BooleanField(read_only=True)
    summary = ImportSummarySerializer(read_only=True)
    rows = ImportRowSerializer(many=True, read_only=True)
