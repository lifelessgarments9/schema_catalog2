(function () {
    function setupSpecifications() {
        const categoryField = document.getElementById("id_category");
        const fields = Array.from(
            document.querySelectorAll('[data-specification-field="true"]')
        );

        if (!categoryField || fields.length === 0) {
            return;
        }

        const rows = fields.map((field) => ({
            field,
            row: field.closest(".form-row"),
        }));
        const description = rows[0]?.row?.closest("fieldset")?.querySelector(".description");

        function updateRows() {
            const categoryId = categoryField.value;
            let visibleCount = 0;
            rows.forEach(({ field, row }) => {
                const visible = categoryId && field.dataset.categoryId === categoryId;
                if (row) {
                    row.hidden = !visible;
                }
                if (visible) {
                    visibleCount += 1;
                }
            });
            if (description) {
                description.hidden = visibleCount > 0;
            }
        }

        categoryField.addEventListener("change", updateRows);
        updateRows();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", setupSpecifications);
    } else {
        setupSpecifications();
    }
})();
