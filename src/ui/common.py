"""Shared Streamlit UI helpers for Fossil Tracker."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from fossil_tracker.config import PROJECT_ROOT, document_dir, image_dir
from fossil_tracker.db import (
    SPECIMEN_FIELDS,
    delete_acquisition_document,
    delete_observation,
    delete_related_link,
    delete_specimen_image,
    delete_specimen_measurement,
    get_acquisition,
    get_locality,
    list_acquisition_documents,
    list_geological_ages,
    list_localities,
    list_observations,
    list_preparation_types,
    list_related_links,
    list_specimen_images,
    list_specimen_measurements,
    next_collection_code,
)


def is_read_only() -> bool:
    """Return whether the current application session forbids data changes."""
    return bool(st.session_state.get("read_only_mode", False))


CONFIDENCE_OPTIONS = ["Unknown", "Low", "Medium", "High"]
OBSERVATION_TYPE_OPTIONS = [
    "",
    "General",
    "Morphology",
    "Condition",
    "Measurement",
    "Research note",
    "Other",
]
SOURCE_TYPE_OPTIONS = [
    "",
    "Seller",
    "Collector",
    "Gift",
    "Field collection",
    "Auction",
    "Unknown",
    "Other",
]


def render_acquisition_documents(acquisition_id: int, db_path: Path) -> None:
    """Render documents linked to one acquisition.

    :param acquisition_id: Acquisition primary key.
    :param db_path: SQLite database path.
    """
    documents = list_acquisition_documents(acquisition_id, db_path)
    if not documents:
        st.info("No documents recorded.")
        return

    for document in documents:
        label = document["title"] or document["document_path"]
        with st.expander(label):
            st.code(document["document_path"], language=None)
            if document["document_type"]:
                st.caption(document["document_type"])

            if document["notes"]:
                st.write(document["notes"])

            if st.button("Delete document", key=f"delete-document-{document['id']}"):
                file_deleted = delete_managed_document_file(document["document_path"])
                delete_acquisition_document(document["id"], db_path)
                if file_deleted:
                    st.warning("Document record and uploaded file deleted.")
                else:
                    st.warning("Document record deleted.")

                st.rerun()


def render_specimen_images(
    specimen_id: int, db_path: Path, allow_delete: bool = False
) -> None:
    """Render images linked to one specimen.

    :param specimen_id: Specimen primary key.
    :param db_path: SQLite database path.
    :param allow_delete: Whether delete buttons should be shown.
    """
    images = list_specimen_images(specimen_id, db_path)
    if not images:
        if allow_delete:
            st.info("No images recorded for this specimen.")

        return

    st.markdown("**Images**")
    columns = st.columns(3)
    for index, image in enumerate(images):
        with columns[index % 3]:
            path = resolve_image_path(image["image_path"])
            if path.exists():
                st.image(
                    str(path), caption=image["caption"] or image["image_type"] or None
                )
            else:
                st.code(image["image_path"], language=None)
                if image["caption"]:
                    st.caption(image["caption"])

            details = image_details(image)
            if details:
                st.caption(details)

            if image["notes"]:
                st.markdown(image["notes"])

            if allow_delete:
                edit_col, delete_col = st.columns([1, 1])
                if edit_col.button(
                    "Edit details", key=f"edit-image-{image['id']}", width="stretch"
                ):
                    st.session_state["editing_image_id"] = image["id"]
                    st.rerun()

                if delete_col.button(
                    "Delete image", key=f"delete-image-{image['id']}", width="stretch"
                ):
                    file_deleted = delete_managed_image_file(image["image_path"])
                    delete_specimen_image(image["id"], db_path)
                    if st.session_state.get("editing_image_id") == image["id"]:
                        st.session_state.pop("editing_image_id", None)

                    if file_deleted:
                        st.warning("Image record and uploaded file deleted.")
                    else:
                        st.warning(
                            "Image record deleted. No managed uploaded file was removed."
                        )

                    st.rerun()


def render_specimen_observations(
    specimen_id: int, db_path: Path, allow_delete: bool = False
) -> None:
    """Render observation notes linked to one specimen.

    :param specimen_id: Specimen primary key.
    :param db_path: SQLite database path.
    :param allow_delete: Whether delete buttons should be shown.
    """
    observations = list_observations(specimen_id, db_path)
    if not observations:
        if allow_delete:
            st.info("No observation notes recorded for this specimen.")

        return

    st.markdown("**Notes**")
    for observation in observations:
        heading = observation["observation_type"] or "Observation"
        if observation["observation_date"]:
            heading = f"{heading} - {observation['observation_date']}"

        with st.expander(heading, expanded=allow_delete):
            st.markdown(observation["notes"])
            if allow_delete:
                edit_col, delete_col = st.columns(2)
                if edit_col.button(
                    "Edit",
                    key=f"edit-observation-{observation['id']}",
                    width="stretch",
                ):
                    st.session_state["editing_observation_id"] = observation["id"]
                    st.rerun()

                if delete_col.button(
                    "Delete",
                    key=f"delete-observation-{observation['id']}",
                    width="stretch",
                ):
                    delete_observation(observation["id"], db_path)
                    if (
                        st.session_state.get("editing_observation_id")
                        == observation["id"]
                    ):
                        st.session_state.pop("editing_observation_id", None)

                    st.warning("Observation deleted.")
                    st.rerun()


def render_specimen_measurements(
    specimen_id: int,
    db_path: Path,
    allow_delete: bool = False,
    selected_id: int | None = None,
) -> int | None:
    """Render measurements linked to one specimen.

    :param specimen_id: Specimen primary key.
    :param db_path: SQLite database path.
    :param allow_delete: Whether delete controls should be shown.
    """
    measurements = list_specimen_measurements(specimen_id, db_path)
    if not measurements:
        if allow_delete:
            st.info("No measurements recorded for this specimen.")

        return None

    rows = [
        {
            "Edit": measurement["id"] == selected_id,
            "Measurement": measurement["measurement_name"],
            "Value": measurement["value"],
            "Unit": measurement["measurement_unit"],
            "Delete": ":material/delete:" if allow_delete else "",
        }
        for measurement in measurements
    ]
    delete_click_key = f"measurement-delete-click-{specimen_id}"

    def queue_measurement_delete() -> None:
        """Queue the row selected through the table's trash icon."""
        click = st.session_state.get(delete_click_key)
        if click is not None and 0 <= click["row"] < len(measurements):
            st.session_state["pending_measurement_delete"] = measurements[click["row"]][
                "id"
            ]

    column_config = {
        "Edit": st.column_config.CheckboxColumn(
            "", width=48, pinned=True, alignment="center"
        ),
        "Measurement": st.column_config.TextColumn("Measurement", width="large"),
        "Value": st.column_config.TextColumn("Value", width="medium"),
        "Unit": st.column_config.TextColumn("Unit", width="small"),
    }
    if allow_delete:
        column_config["Delete"] = st.column_config.ButtonColumn(
            "",
            width=48,
            alignment="center",
            type="tertiary",
            on_click=queue_measurement_delete,
            key=delete_click_key,
        )

    edited_rows = st.data_editor(
        rows,
        width="stretch",
        hide_index=True,
        disabled=["Measurement", "Value", "Unit"],
        column_config=column_config,
        column_order=[
            "Edit",
            "Measurement",
            "Value",
            "Unit",
            *(("Delete",) if allow_delete else ()),
        ],
        key=f"specimen-measurements-{specimen_id}-{selected_id or 'new'}",
    )
    checked_ids = [
        measurement["id"]
        for measurement, row in zip(measurements, edited_rows)
        if row["Edit"]
    ]
    newly_checked = [
        measurement_id
        for measurement_id in checked_ids
        if measurement_id != selected_id
    ]
    new_selected_id = (
        newly_checked[-1]
        if newly_checked
        else selected_id
        if selected_id in checked_ids
        else None
    )

    pending_id = st.session_state.get("pending_measurement_delete")
    pending_measurement = next(
        (
            measurement
            for measurement in measurements
            if measurement["id"] == pending_id
        ),
        None,
    )
    if pending_id is not None and pending_measurement is None:
        st.session_state.pop("pending_measurement_delete", None)

    if pending_measurement:
        st.warning(f"Delete {pending_measurement['measurement_name']} measurement?")
        confirm_col, cancel_col = st.columns(2)
        if confirm_col.button(
            "Confirm delete", key=f"confirm-measurement-{pending_id}", width="stretch"
        ):
            delete_specimen_measurement(pending_id, db_path)
            st.session_state.pop("pending_measurement_delete", None)
            if st.session_state.get("editing_measurement_id") == pending_id:
                st.session_state.pop("editing_measurement_id", None)

            st.warning("Measurement deleted.")
            st.rerun()

        if cancel_col.button(
            "Cancel", key=f"cancel-measurement-{pending_id}", width="stretch"
        ):
            st.session_state.pop("pending_measurement_delete", None)
            st.rerun()

    return new_selected_id


def render_related_links(
    specimen_id: int, db_path: Path, allow_delete: bool = False
) -> None:
    """Render Field Notes links linked to one specimen.

    :param specimen_id: Specimen primary key.
    :param db_path: SQLite database path.
    :param allow_delete: Whether delete controls should be shown.
    """
    links = list_related_links(specimen_id, db_path)
    if not links:
        if allow_delete:
            st.info("No related links recorded for this specimen.")

        return

    st.markdown("**Field Notes links**")
    for link in links:
        title = link["title"] or link["url"]
        if allow_delete:
            link_col, action_col = st.columns([5, 1])
            link_col.markdown(f"[{title}]({link['url']})")
            if link["description"]:
                link_col.write(link["description"])

            if action_col.button("Delete", key=f"delete-related-link-{link['id']}"):
                st.session_state["pending_related_link_delete"] = link["id"]
                st.rerun()

            if st.session_state.get("pending_related_link_delete") == link["id"]:
                confirm_col, cancel_col = st.columns([1, 1])
                if confirm_col.button(
                    "Confirm delete", key=f"confirm-related-link-{link['id']}"
                ):
                    delete_related_link(link["id"], db_path)
                    st.session_state.pop("pending_related_link_delete", None)
                    st.warning("Link deleted.")
                    st.rerun()

                if cancel_col.button("Cancel", key=f"cancel-related-link-{link['id']}"):
                    st.session_state.pop("pending_related_link_delete", None)
                    st.rerun()
        else:
            st.markdown(f"- [{title}]({link['url']})")
            if link["description"]:
                st.write(link["description"])


def specimen_inputs(
    prefix: str, specimen: dict | None = None, db_path: Path | None = None
) -> dict:
    """Render shared specimen input controls.

    :param prefix: Stable key prefix for Streamlit widgets.
    :param specimen: Existing specimen values for edit mode.
    :param db_path: Optional SQLite database path.
    :return: Values keyed by specimen field name.
    """
    data = dict(specimen or {})
    values: dict[str, object] = {}
    collection_code = data.get("collection_code", "")
    if not specimen:
        collection_code = next_collection_code(db_path)

    basic = st.columns([1, 2, 1])
    values["collection_code"] = basic[0].text_input(
        "Collection code", value=collection_code, key=f"{prefix}-collection-code"
    )
    values["title"] = basic[1].text_input(
        "Title", value=data.get("title", ""), key=f"{prefix}-title"
    )
    values["common_name"] = basic[2].text_input(
        "Common name", value=data.get("common_name", ""), key=f"{prefix}-common-name"
    )

    geological_age_records = list_geological_ages(db_path)
    locality_records = list_localities(db_path)
    preparation_records = list_preparation_types(db_path)
    values["taxon_id"] = data.get("taxon_id", "")
    context = st.columns([1, 1])
    values["geological_age_id"] = context[0].selectbox(
        "Geological age / period",
        record_ids(geological_age_records),
        format_func=lambda value: record_option_label(
            value, geological_age_records, geological_age_label
        ),
        index=record_index(geological_age_records, data.get("geological_age_id")),
        key=f"{prefix}-age-id",
    )
    values["locality_id"] = context[1].selectbox(
        "Formation or locality",
        record_ids(locality_records),
        format_func=lambda value: record_option_label(
            value, locality_records, locality_label
        ),
        index=record_index(locality_records, data.get("locality_id")),
        key=f"{prefix}-locality-id",
    )
    place = st.columns([1, 1, 1])
    locality = get_locality(values["locality_id"], db_path)
    country_display_key = f"{prefix}-country-display"
    country_display_value = (
        locality["country"] if locality and locality["country"] else ""
    )
    st.session_state[country_display_key] = country_display_value
    place[0].text_input(
        "Country / region",
        key=country_display_key,
        disabled=True,
    )
    values["storage_location"] = place[1].text_input(
        "Storage location",
        value=data.get("storage_location", ""),
        key=f"{prefix}-storage",
    )
    values["preparation_type_id"] = place[2].selectbox(
        "Preparation type",
        record_ids(preparation_records),
        format_func=lambda value: record_option_label(
            value, preparation_records, lambda row: row["name"]
        ),
        index=record_index(preparation_records, data.get("preparation_type_id")),
        key=f"{prefix}-preparation-type-id",
    )

    values["acquisition_id"] = data.get("acquisition_id", "")
    values["description"] = st.text_area(
        "Description", value=data.get("description", ""), key=f"{prefix}-description"
    )
    return {field: values.get(field, "") for field in SPECIMEN_FIELDS}


def save_uploaded_image(uploaded_file, specimen: dict) -> str:
    """Save an uploaded Streamlit file and return its stored filename.

    :param uploaded_file: Streamlit uploaded file object.
    :param specimen: Specimen row used for the filename prefix.
    :return: Image filename stored in the configured image folder.
    """
    storage_dir = image_dir()
    storage_dir.mkdir(parents=True, exist_ok=True)
    collection_code = safe_filename(str(specimen["collection_code"]))
    original_name = safe_filename(uploaded_file.name)
    destination = unique_path(
        storage_dir / specimen_upload_filename(collection_code, original_name)
    )
    destination.write_bytes(uploaded_file.getbuffer())
    return destination.name


def save_uploaded_document(uploaded_file, specimen: dict) -> str:
    """Save an uploaded acquisition document and return its stored filename.

    :param uploaded_file: Streamlit uploaded file object.
    :param specimen: Specimen row used for the filename prefix.
    :return: Document filename stored in the configured document folder.
    """
    storage_dir = document_dir()
    storage_dir.mkdir(parents=True, exist_ok=True)
    collection_code = safe_filename(str(specimen["collection_code"]))
    original_name = safe_filename(uploaded_file.name)
    destination = unique_path(
        storage_dir / specimen_upload_filename(collection_code, original_name)
    )
    destination.write_bytes(uploaded_file.getbuffer())
    return destination.name


def resolve_document_path(stored_path: str) -> Path:
    """Resolve a stored document path against the configured document folder.

    :param stored_path: Stored filename, relative path, project-relative path, or absolute path.
    :return: Best matching filesystem path.
    """
    path = Path(stored_path)
    if path.is_absolute():
        return path

    storage_dir = document_dir()
    configured_path = storage_dir / path
    project_path = PROJECT_ROOT / path
    if project_path.exists():
        try:
            project_path.relative_to(storage_dir)
            return project_path
        except ValueError:
            pass

    return configured_path


def delete_managed_document_file(stored_path: str) -> bool:
    """Delete a document file only when it belongs to the configured document folder.

    :param stored_path: Stored document path.
    :return: True when a file was deleted.
    """
    path = resolve_document_path(stored_path)
    storage_dir = document_dir()
    try:
        path.resolve().relative_to(storage_dir.resolve())
    except FileNotFoundError, ValueError:
        return False

    if not path.is_file():
        return False

    path.unlink()
    return True


def safe_filename(value: str) -> str:
    """Convert a display value into a filesystem-safe filename segment.

    :param value: Raw filename or label.
    :return: Safe filename segment.
    """
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    cleaned = cleaned.strip(".-")
    return cleaned or "image"


def specimen_upload_filename(collection_code: str, original_name: str) -> str:
    """Return an upload filename with the collection code included once."""
    if (
        original_name == collection_code
        or original_name.startswith(f"{collection_code}-")
        or original_name.startswith(f"{collection_code}_")
    ):
        return original_name

    return f"{collection_code}_{original_name}"


def unique_path(path: Path) -> Path:
    """Return a non-existing path by adding a numeric suffix when needed.

    :param path: Preferred filesystem path.
    :return: Available filesystem path.
    """
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    for counter in range(1, 1000):
        candidate = path.with_name(f"{stem}-{counter}{suffix}")
        if not candidate.exists():
            return candidate

    raise RuntimeError("Could not create a unique image filename.")


def resolve_image_path(image_path: str) -> Path:
    """Resolve a stored image path for display.

    :param image_path: Stored image filename, or legacy relative/absolute image path.
    :return: Absolute image path.
    """
    path = Path(image_path).expanduser()
    if path.is_absolute():
        return path

    if path.parent == Path("."):
        return image_dir() / path

    return PROJECT_ROOT / path


def managed_image_file_path(image_path: str) -> Path | None:
    """Return a deletable image path when it is inside the configured image folder.

    :param image_path: Stored relative or absolute image path.
    :return: Existing file path inside the image folder, or None.
    """
    path = resolve_image_path(image_path)
    try:
        resolved_path = path.resolve(strict=False)
        resolved_image_dir = image_dir().resolve(strict=False)
        resolved_path.relative_to(resolved_image_dir)
    except ValueError:
        return None

    if resolved_path.is_file():
        return resolved_path

    return None


def delete_managed_image_file(image_path: str) -> bool:
    """Delete an image file only when it belongs to the configured image folder.

    :param image_path: Stored relative or absolute image path.
    :return: Whether a file was deleted.
    """
    path = managed_image_file_path(image_path)
    if path is None:
        return False

    path.unlink()
    return True


def image_details(image: dict) -> str:
    """Build a compact image metadata label.

    :param image: Image row.
    :return: Human-readable metadata string.
    """
    parts = [
        image["image_type"],
        image["photographer"],
        image["date_taken"],
        image["licence"],
    ]
    return " | ".join(str(part) for part in parts if part)


def search_result_row(specimen: dict, db_path: Path) -> dict[str, str]:
    """Build one row for the Search results table.

    :param specimen: Specimen row.
    :param db_path: SQLite database path.
    :return: Display row keyed by table column.
    """
    locality = get_locality(specimen["locality_id"], db_path)
    acquisition = get_acquisition(specimen["acquisition_id"], db_path)
    country_region = ""
    if locality:
        country_region = ", ".join(
            part for part in [locality["country"], locality["region"]] if part
        )

    return {
        "Collection Code": specimen["collection_code"] or "",
        "Title": specimen["title"] or "",
        "Common Name": specimen["common_name"] or "",
        "Country/Region": country_region,
        "Acquisition Date": acquisition["acquisition_date"] if acquisition else "",
    }


def render_search_results(
    specimens: list[dict], db_path: Path, *, key: str = "specimen-search-results"
) -> None:
    """Render Search results with row selection for editing.

    :param specimens: Matching specimen rows.
    :param db_path: SQLite database path.
    """
    rows = [
        {
            "Specimen Id": specimen["id"],
            **search_result_row(specimen, db_path),
        }
        for specimen in specimens
    ]
    event = st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key=key,
        column_order=[
            "Collection Code",
            "Title",
            "Common Name",
            "Country/Region",
            "Acquisition Date",
        ],
    )

    selected_rows = event.selection.rows
    if not selected_rows:
        return

    selected_index = selected_rows[0]
    st.session_state["current_specimen_id"] = int(rows[selected_index]["Specimen Id"])
    st.session_state["pending_main_tab"] = "Edit specimen"
    st.rerun()


def render_taxonomy_table(records: list[dict]) -> None:
    """Render taxonomy records as a scan-friendly table.

    :param records: Taxonomy rows to display.
    """
    if not records:
        st.info("No records yet.")
        return

    st.dataframe(
        [
            {
                "Scientific name": " ".join(
                    part for part in [row["genus"], row["species"]] if part
                )
                or "",
                "Kingdom": row["kingdom"] or "",
                "Phylum": row["phylum"] or "",
                "Class": row["class_name"] or "",
                "Subclass": row["subclass"] or "",
                "Order": row["order_name"] or "",
                "Family": row["family"] or "",
                "Confidence": row["identification_confidence"] or "",
                "Notes": row["identification_notes"] or "",
            }
            for row in records
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "Scientific name": st.column_config.TextColumn(
                "Scientific name", width="medium"
            ),
            "Notes": st.column_config.TextColumn("Notes", width="large"),
        },
    )


def _render_selectable_reference_table(
    rows: list[dict],
    records: list[dict],
    selected_id: int | None,
    *,
    key: str,
    column_config: dict | None = None,
) -> int | None:
    """Render a reference table with a single checkbox-based edit selection."""
    if not records:
        st.info("No records yet.")
        return None

    display_rows = [
        {"Edit": row["id"] == selected_id, **display_row}
        for row, display_row in zip(records, rows)
    ]
    edited_rows = st.data_editor(
        display_rows,
        width="stretch",
        hide_index=True,
        disabled=[column for column in display_rows[0] if column != "Edit"],
        column_config={
            "Edit": st.column_config.CheckboxColumn(
                "", width=48, pinned=True, alignment="center"
            ),
            **(column_config or {}),
        },
        key=f"{key}-{selected_id or 'new'}",
    )
    checked_ids = [
        record["id"]
        for record, edited_row in zip(records, edited_rows)
        if edited_row["Edit"]
    ]
    newly_checked = [record_id for record_id in checked_ids if record_id != selected_id]
    return (
        newly_checked[-1]
        if newly_checked
        else (selected_id if selected_id in checked_ids else None)
    )


def render_geological_age_table(
    records: list[dict],
    selected_id: int | None = None,
    *,
    key: str = "geological-age-table",
) -> int | None:
    """Render geological age records as a scan-friendly table.

    :param records: Geological age rows to display.
    """
    return _render_selectable_reference_table(
        [
            {
                "Era": row["era"] or "",
                "Period": row["period"] or "",
                "Epoch": row["epoch"] or "",
                "Stage": row["stage"] or "",
                "Max Ma": row["max_ma"] if row["max_ma"] is not None else "",
                "Min Ma": row["min_ma"] if row["min_ma"] is not None else "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Max Ma": st.column_config.NumberColumn("Max Ma", format="%.2f"),
            "Min Ma": st.column_config.NumberColumn("Min Ma", format="%.2f"),
        },
    )


def render_locality_table(
    records: list[dict], selected_id: int | None = None, *, key: str = "locality-table"
) -> int | None:
    """Render locality records as a scan-friendly table.

    :param records: Locality rows to display.
    """
    return _render_selectable_reference_table(
        [
            {
                "Locality": row["locality_name"] or "",
                "Formation": row["formation"] or "",
                "Member": row["member"] or "",
                "Region": row["region"] or "",
                "Country": row["country"] or "",
                "Latitude": row["latitude"] if row["latitude"] is not None else "",
                "Longitude": row["longitude"] if row["longitude"] is not None else "",
                "Precision": row["locality_precision"] or "",
                "Notes": row["locality_notes"] or "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Latitude": st.column_config.NumberColumn("Latitude", format="%.6f"),
            "Longitude": st.column_config.NumberColumn("Longitude", format="%.6f"),
            "Notes": st.column_config.TextColumn("Notes", width="large"),
        },
    )


def render_preparation_type_table(
    records: list[dict],
    selected_id: int | None = None,
    *,
    key: str = "preparation-type-table",
) -> int | None:
    """Render preparation type records as a scan-friendly table.

    :param records: Preparation type rows to display.
    """
    return _render_selectable_reference_table(
        [
            {
                "Name": row["name"] or "",
                "Description": row["description"] or "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Name": st.column_config.TextColumn("Name", width="medium"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )


def render_licence_table(
    records: list[dict], selected_id: int | None = None, *, key: str = "licence-table"
) -> int | None:
    """Render licence reference records as a scan-friendly table.

    :param records: Licence rows to display.
    """
    return _render_selectable_reference_table(
        [
            {
                "Licence name": row["name"] or "",
                "Licence URL": row["url"] or "",
                "Licence notes": row["notes"] or "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Licence name": st.column_config.TextColumn("Licence name", width="medium"),
            "Licence URL": st.column_config.LinkColumn("Licence URL", width="medium"),
            "Licence notes": st.column_config.TextColumn(
                "Licence notes", width="large"
            ),
        },
    )


def render_measurement_type_table(
    records: list[dict],
    selected_id: int | None = None,
    *,
    key: str = "measurement-type-table",
) -> int | None:
    """Render measurement type records as a scan-friendly table.

    :param records: Measurement type rows to display.
    """
    return _render_selectable_reference_table(
        [
            {
                "Name": row["name"] or "",
                "Unit": row["unit"] or "",
                "Description": row["description"] or "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Name": st.column_config.TextColumn("Name", width="medium"),
            "Unit": st.column_config.TextColumn("Unit", width="small"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )


def render_simple_type_table(
    records: list[dict],
    selected_id: int | None = None,
    *,
    key: str = "simple-type-table",
) -> int | None:
    """Render reference type records as a scan-friendly table."""
    return _render_selectable_reference_table(
        [
            {
                "Name": row["name"] or "",
                "Description": row["description"] or "",
            }
            for row in records
        ],
        records,
        selected_id,
        key=key,
        column_config={
            "Name": st.column_config.TextColumn("Name", width="medium"),
            "Description": st.column_config.TextColumn("Description", width="large"),
        },
    )


def record_ids(records: list[dict]) -> list[int | None]:
    """Return selectbox option ids with an initial blank option.

    :param records: Rows containing id values.
    :return: List of ids prefixed with None.
    """
    return [None, *[record["id"] for record in records]]


def record_index(records: list[dict], current_id: object) -> int:
    """Return the selectbox index for a current record id.

    :param records: Rows containing id values.
    :param current_id: Currently selected id.
    :return: Selectbox index.
    """
    if current_id in {None, ""}:
        return 0

    ids = [record["id"] for record in records]
    try:
        return ids.index(int(current_id)) + 1
    except ValueError, TypeError:
        return 0


def record_option_label(value: int | None, records: list[dict], label_func) -> str:
    """Render one selectbox option label.

    :param value: Selected option id.
    :param records: Rows containing id values.
    :param label_func: Function that renders a row label.
    :return: Display label for the option.
    """
    if value is None:
        return "Not recorded"

    for record in records:
        if record["id"] == value:
            return label_func(record)

    return "Not recorded"


def option_index(options: list[str], value: object) -> int:
    """Return the index of a value in a fixed option list.

    :param options: Available options.
    :param value: Current value.
    :return: Matching index, or 0 when absent.
    """
    try:
        return options.index(str(value or ""))
    except ValueError:
        return 0


def specimen_choice_index(specimens: list[dict]) -> int:
    """Return the specimen selectbox index for the current session specimen.

    :param specimens: Specimen rows containing id values.
    :return: Selectbox index.
    """
    current_id = st.session_state.get("current_specimen_id")
    if current_id in {None, ""}:
        return 0

    ids = [row["id"] for row in specimens]
    try:
        return ids.index(int(current_id))
    except ValueError, TypeError:
        return 0


def remember_selected_specimen(widget_key: str, choices: dict[str, int]) -> None:
    """Store the specimen id chosen in a selectbox callback.

    :param widget_key: Selectbox session-state key.
    :param choices: Mapping of selectbox labels to specimen ids.
    """
    selected_label = st.session_state.get(widget_key)
    if selected_label in choices:
        st.session_state["current_specimen_id"] = choices[selected_label]


def remember_default_specimen(selected_label: str, choices: dict[str, int]) -> None:
    """Initialize the current specimen id when no prior selection exists.

    :param selected_label: Currently selected selectbox label.
    :param choices: Mapping of selectbox labels to specimen ids.
    """
    if "current_specimen_id" not in st.session_state and selected_label in choices:
        st.session_state["current_specimen_id"] = choices[selected_label]


def validate_related_link_url(url: str) -> str | None:
    """Validate a related link URL enough to catch obvious mistakes.

    :param url: Trimmed URL value.
    :return: Error message, or None when valid.
    """
    if not url:
        return "URL is required."

    if re.search(r"\s", url):
        return "URL cannot contain spaces."

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return "Enter a full URL starting with http:// or https://."

    return None


def taxonomy_label(taxon: dict | None) -> str:
    """Build a display label for a taxonomy row.

    :param taxon: Taxonomy row or None.
    :return: Display label.
    """
    if not taxon:
        return ""

    scientific_name = " ".join(
        part for part in [taxon["genus"], taxon["species"]] if part
    )
    higher_taxonomy = " / ".join(
        part
        for part in [
            taxon["kingdom"],
            taxon["phylum"],
            taxon["class_name"],
            taxon["subclass"],
            taxon["order_name"],
            taxon["family"],
        ]
        if part
    )
    base = scientific_name or taxon["identification_notes"] or higher_taxonomy
    confidence = taxon["identification_confidence"]
    if confidence and confidence != "Unknown":
        return f"{base} ({confidence})"

    return base or "Unnamed taxon"


def locality_label(locality: dict | None) -> str:
    """Build a display label for a locality row.

    :param locality: Locality row or None.
    :return: Display label.
    """
    if not locality:
        return ""

    place = ", ".join(
        part
        for part in [locality["locality_name"], locality["region"], locality["country"]]
        if part
    )
    stratigraphy = " / ".join(
        part for part in [locality["formation"], locality["member"]] if part
    )
    if place and stratigraphy:
        return f"{place} - {stratigraphy}"

    return place or stratigraphy or "Unnamed locality"


def geological_age_label(age: dict | None) -> str:
    """Build a display label for a geological age row.

    :param age: Geological age row or None.
    :return: Display label.
    """
    if not age:
        return ""

    parts = [age["era"], age["period"], age["epoch"], age["stage"]]
    label = " / ".join(part for part in parts if part)
    range_label = ""
    if age["max_ma"] is not None or age["min_ma"] is not None:
        range_label = f" ({_blank(age['max_ma'])}-{_blank(age['min_ma'])} Ma)"

    return f"{label or 'Unnamed age'}{range_label}"


def _blank(value: object) -> str:
    """Render empty values consistently in the UI.

    :param value: Value to render.
    :return: String value or "Not recorded".
    """
    return str(value) if value else "Not recorded"
