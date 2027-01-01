from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
from django.test import SimpleTestCase

from apps.RAG.pipeline import (
    process_docx_chunks,
    process_pdf_chunks,
    preprocess_text,
    run_rag_pipeline,
)
from apps.RAG.retrieval.rag_service import RAGConfig, RAGService
from apps.RAG.retrieval.table_analysis import (
    analyze_table_question,
    analyze_tables,
    execute_query_plan,
    has_extracted_table,
    table_records_to_dataframes,
)
from apps.documents.extractors.docx_extractor import extract_docx
from apps.documents.extractors.pdf_extractor import (
    _extract_page_with_tables,
    _table_to_text,
)


STUDENTS = [
    ("Aarav Rao", "101", "82.4%"),
    ("Priya Patel", "102", "92.4%"),
    ("Sneha Iyer", "103", "95.1%"),
    ("Karan Singh", "104", "64.7%"),
    ("Ishita Gupta", "105", "91.8%"),
    ("Neha Verma", "106", "93.7%"),
    ("Rohan Shah", "107", "88.0%"),
    ("Ananya Desai", "108", "85.0%"),
    ("Vihaan Mehta", "109", "79.0%"),
    ("Diya Nair", "110", "89.0%"),
    ("Arjun Kulkarni", "111", "87.0%"),
    ("Meera Joshi", "112", "80.0%"),
    ("Kabir Khan", "113", "76.0%"),
    ("Sana Ali", "114", "90.0%"),
]

EMPLOYEE_TABLE = [
    ["Sr. No.", "Employee Name", "Employee ID", "Department", "Tasks Completed", "Tasks Pending", "Performance (%)", "Salary (₹)"],
    ["1", "Aarav Sharma", "EMP101", "IT", "45", "5", "90", "45000"],
    ["2", "Priya Patel", "EMP102", "HR", "38", "12", "82", "38000"],
    ["3", "Rohan Mehta", "EMP103", "Sales", "50", "2", "96", "42000"],
    ["4", "Sneha Iyer", "EMP104", "IT", "48", "3", "95", "52000"],
    ["5", "Karan Singh", "EMP105", "Finance", "25", "20", "65", "35000"],
    ["6", "Ananya Reddy", "EMP106", "HR", "42", "8", "88", "41000"],
    ["7", "Vikram Nair", "EMP107", "Sales", "32", "15", "74", "36000"],
    ["8", "Ishita Gupta", "EMP108", "IT", "46", "4", "93", "49000"],
    ["9", "Arjun Desai", "EMP109", "Finance", "29", "18", "70", "34000"],
    ["10", "Meera Joshi", "EMP110", "HR", "44", "6", "91", "43000"],
    ["11", "Sahil Khan", "EMP111", "Sales", "35", "10", "79", "39000"],
    ["12", "Tanvi Kulkarni", "EMP112", "IT", "47", "3", "94", "50000"],
    ["13", "Aditya Rao", "EMP113", "Finance", "40", "9", "85", "40000"],
    ["14", "Neha Verma", "EMP114", "Sales", "49", "1", "98", "55000"],
    ["15", "Rahul Kapoor", "EMP115", "HR", "30", "16", "72", "37000"],
    ["16", "Pooja Shah", "EMP116", "IT", "41", "7", "87", "46000"],
    ["17", "Manish Kumar", "EMP117", "Finance", "36", "11", "80", "39000"],
    ["18", "Kavya Menon", "EMP118", "Sales", "43", "5", "89", "44000"],
    ["19", "Dev Malhotra", "EMP119", "IT", "28", "17", "68", "33000"],
    ["20", "Riya Das", "EMP120", "HR", "45", "4", "92", "47000"],
]


def make_table_text():
    rows = ["[TABLE START]", "Header: Student Name | Roll Number | Percentage"]
    rows.extend(
        f"Row {index}: {name} | {roll} | {percentage}"
        for index, (name, roll, percentage) in enumerate(STUDENTS, start=1)
    )
    rows.append("[TABLE END]")
    return "\n".join(rows)


def make_table_records():
    chunks = process_docx_chunks(make_table_text(), 200, 40)
    return [
        {
            "extension": ".docx",
            "document_type": "docx",
            "filename": "results.docx",
            "chunk_index": index,
            "chunk_text": chunk,
            "user_id": 1,
            "chat_id": 52,
        }
        for index, chunk in enumerate(chunks)
    ]


class TableAnalysisTests(SimpleTestCase):
    def setUp(self):
        self.records = make_table_records()

    def test_highest_percentage(self):
        self.assertIn(
            "Sneha Iyer",
            analyze_table_question("Who scored the highest percentage?", self.records),
        )
        self.assertIn("95.1%", analyze_table_question(
            "Who scored the highest percentage?", self.records
        ))

    def test_lowest_percentage(self):
        answer = analyze_table_question("Who scored the lowest percentage?", self.records)
        self.assertIn("Karan Singh", answer)
        self.assertIn("64.7%", answer)

    def test_students_above_90_percent(self):
        answer = analyze_table_question("Which students scored above 90%?", self.records)
        self.assertEqual(
            answer,
            "Students: Priya Patel, Sneha Iyer, Ishita Gupta, Neha Verma.",
        )

    def test_total_students(self):
        self.assertEqual(
            analyze_table_question("How many students are there in total?", self.records),
            "Total students: 14.",
        )

    def test_percentage_point_difference(self):
        self.assertEqual(
            analyze_table_question(
                "What is the difference between highest and lowest percentages?",
                self.records,
            ),
            "The difference is 30.4 percentage points.",
        )

    def test_small_table_stays_in_one_chunk_and_large_rows_are_not_split(self):
        small = "[TABLE START]\nHeader: Name | Percentage\nRow 1: A Student | 95%\n[TABLE END]"
        self.assertEqual(process_docx_chunks(small, 500, 100), [small])

        chunks = process_docx_chunks(make_table_text(), 200, 40)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertIn("Header: Student Name | Roll Number | Percentage", chunk)
            self.assertTrue(chunk.startswith("[TABLE START]"))
            self.assertTrue(chunk.endswith("[TABLE END]"))
        row_text = "\n".join(chunks)
        for index, (name, roll, percentage) in enumerate(STUDENTS, start=1):
            self.assertIn(f"Row {index}: {name} | {roll} | {percentage}", row_text)

        legacy = (
            "[TABLE START]\n"
            "Row 1: Column 1: Student Name | Column 2: Roll Number | Column 3: Percentage\n"
            "Row 2: Column 1: Sneha Iyer | Column 2: 103 | Column 3: 95.1%\n"
            "[TABLE END]"
        )
        legacy_chunks = process_docx_chunks(legacy, 100, 20)
        self.assertIn("Header: Student Name | Roll Number | Percentage", legacy_chunks[0])
        self.assertIn("Row 1: Sneha Iyer | 103 | 95.1%", legacy_chunks[0])

    def test_docx_extraction_and_cleaning_preserve_table_structure(self):
        document = Document()
        table = document.add_table(rows=2, cols=3)
        for cell, value in zip(table.rows[0].cells, ("Student Name", "Roll Number", "Percentage")):
            cell.text = value
        for cell, value in zip(table.rows[1].cells, ("Sneha Iyer", "103", "95.1%")):
            cell.text = value
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "results.docx"
            document.save(path)
            extracted = extract_docx(path)

        cleaned = preprocess_text(extracted, "docx")
        self.assertIn("Header: Student Name | Roll Number | Percentage", cleaned)
        self.assertIn("Row 1: Sneha Iyer | 103 | 95.1%", cleaned)

    def test_pdf_extractor_uses_structured_cells_instead_of_positioned_words(self):
        class FakeTable:
            bbox = (0, 0, 100, 100)

            def extract(self):
                return [
                    ["Employee Name", "Performance (%)", "Salary (₹)"],
                    ["Aarav Sharma", "90", "45000"],
                ]

        class FakePage:
            def find_tables(self):
                return type("Tables", (), {"tables": [FakeTable()]})()

            def get_text(self, kind):
                if kind == "blocks":
                    return [(0, 0, 100, 100, "table content")]
                if kind == "words":
                    raise AssertionError("PDF table words must not be reconstructed")
                return ""

        extracted = _extract_page_with_tables(FakePage())
        self.assertIn("Header: Employee Name | Performance (%) | Salary (₹)", extracted)
        self.assertIn("Row 1: Aarav Sharma | 90 | 45000", extracted)

    def test_pdf_table_chunking_preserves_complete_dataset_and_row_provenance(self):
        table_text = _table_to_text(EMPLOYEE_TABLE, "Table 1")
        chunks = process_pdf_chunks([table_text], ".pdf")
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk["page_start"] == 1 for chunk in chunks))
        self.assertTrue(all(chunk["page_end"] == 1 for chunk in chunks))

        records = [
            {
                "extension": ".pdf",
                "filename": "employee_data.pdf",
                "chunk_index": index,
                "page_start": chunk["page_start"],
                "page_end": chunk["page_end"],
                "chunk_text": chunk["text"],
            }
            for index, chunk in enumerate(chunks)
        ]
        table = table_records_to_dataframes(records)[0]
        frame = table["dataframe"]
        self.assertEqual(list(frame.columns), EMPLOYEE_TABLE[0])
        self.assertEqual(len(frame), 20)
        self.assertEqual(frame["Employee Name"].iloc[0], "Aarav Sharma")
        self.assertEqual(frame["Employee Name"].iloc[-1], "Riya Das")
        for row_index, expected_row in enumerate(EMPLOYEE_TABLE[1:]):
            actual_row = frame.iloc[row_index].tolist()
            for column_index, expected_value in enumerate(expected_row):
                if column_index in {0, 4, 5, 6, 7}:
                    self.assertEqual(float(actual_row[column_index]), float(expected_value))
                else:
                    self.assertEqual(actual_row[column_index], expected_value)
        self.assertEqual(
            [item["row"] for item in frame.attrs["row_provenance"]],
            list(range(1, 21)),
        )
        self.assertEqual(table["source"]["filename"], "employee_data.pdf")
        self.assertEqual(table["source"]["table_name"], "Table 1")
        self.assertEqual(table["source"]["page"], {"start": 1, "end": 1})

        ranking = execute_query_plan(frame, {
            "operation": "rank",
            "column": "Performance (%)",
            "entity_column": "Employee Name",
            "limit": 3,
        })["result"]["rows"]
        self.assertEqual(
            [(row["Employee Name"], row["Performance (%)"]) for row in ranking],
            [("Neha Verma", 98.0), ("Rohan Mehta", 96.0), ("Sneha Iyer", 95.0)],
        )
        salary = execute_query_plan(frame, {
            "operation": "aggregate",
            "column": "Salary (₹)",
            "stat": "sum",
        })["result"]["value"]
        self.assertEqual(salary, 845000.0)

    def test_pdf_overlap_rows_deduplicate_by_provenance_not_cell_values(self):
        def chunk(*rows):
            return "\n".join([
                "[TABLE START]",
                "Table 1:",
                "Header: Employee Name | Tasks Completed",
                *rows,
                "[TABLE END]",
            ])

        records = [
            {
                "extension": ".pdf",
                "filename": "employees.pdf",
                "page_start": 1,
                "page_end": 1,
                "chunk_index": 0,
                "chunk_text": chunk(
                    "Row 1: Same Person | 5",
                    "Row 2: Same Person | 5",
                ),
            },
            {
                "extension": ".pdf",
                "filename": "employees.pdf",
                "page_start": 1,
                "page_end": 1,
                "chunk_index": 1,
                "chunk_text": chunk(
                    "Row 2: Same Person | 5",
                    "Row 3: Same Person | 5",
                ),
            },
        ]
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        self.assertEqual(len(frame), 3)
        self.assertEqual(frame["Employee Name"].tolist(), ["Same Person"] * 3)
        self.assertEqual(
            [item["row"] for item in frame.attrs["row_provenance"]],
            [1, 2, 3],
        )

    def test_generic_docx_headers_are_preserved_by_existing_extractor(self):
        document = Document()
        table = document.add_table(rows=2, cols=3)
        for cell, value in zip(table.rows[0].cells, ("Team Member", "Tasks Completed", "Division")):
            cell.text = value
        for cell, value in zip(table.rows[1].cells, ("Rae", "8", "North")):
            cell.text = value
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "work.docx"
            document.save(path)
            extracted = extract_docx(path)
        self.assertIn("Header: Team Member | Tasks Completed | Division", extracted)
        self.assertIn("Row 1: Rae | 8 | North", extracted)
        cleaned = preprocess_text(extracted, "docx")
        result = analyze_tables(
            "Who completed the most tasks?",
            [{"filename": "work.docx", "chunk_text": cleaned}],
        )
        self.assertEqual(result["result"]["rows"][0]["Team Member"], "Rae")

    def test_pipeline_uses_all_scoped_docx_rows_for_analytics(self):
        metadata = {str(index): row for index, row in enumerate(self.records)}
        metadata[str(len(self.records))] = {
            "extension": ".docx",
            "document_type": "docx",
            "filename": "other-results.docx",
            "chunk_index": 0,
            "chunk_text": (
                "[TABLE START]\n"
                "Header: Student Name | Roll Number | Percentage\n"
                "Row 1: Other Student | 999 | 99.9%\n"
                "[TABLE END]"
            ),
            "user_id": 2,
            "chat_id": 99,
        }

        class FakeLoader:
            def ensure_fresh(self):
                pass

            def get_index(self):
                return SimpleNamespace(ntotal=len(metadata))

            def get_metadata(self):
                return metadata

        service = RAGService(loader=FakeLoader())
        result = run_rag_pipeline(
            "Who scored the highest percentage?",
            user_id=1,
            chat_id=52,
            config=RAGConfig(user_id=1, chat_id=52, top_k=1),
            rag_service=service,
            use_memory=False,
        )
        self.assertIn("Sneha Iyer", result["answer"])
        self.assertEqual(len(result["retrieved_chunks"]), len(self.records))


def make_generic_records(headers, rows, filename="data.docx", **metadata):
    table = [
        "[TABLE START]",
        "Header: " + " | ".join(headers),
        *(
            f"Row {index}: " + " | ".join("" if value is None else str(value) for value in row)
            for index, row in enumerate(rows, start=1)
        ),
        "[TABLE END]",
    ]
    return [{
        "extension": ".docx",
        "filename": filename,
        "chunk_text": "\n".join(table),
        **metadata,
    }]


class GeneralTableAnalysisTests(SimpleTestCase):
    def test_student_ranking_uses_dynamic_column_names(self):
        records = make_generic_records(
            ["Learner", "Final Exam %"],
            [["Asha", "92%"], ["Ravi", "98%"], ["Mina", "98%"], ["Omar", "77%"]],
            page_start=4,
            page_end=4,
        )
        table = table_records_to_dataframes(records)[0]
        result = execute_query_plan(table["dataframe"], {
            "operation": "rank",
            "column": "Final Exam %",
            "entity_column": "Learner",
            "limit": 1,
        })
        self.assertEqual(result["result"]["count"], 2)
        self.assertEqual(
            [row["Learner"] for row in result["result"]["rows"]],
            ["Ravi", "Mina"],
        )
        self.assertEqual(table["source"]["page"], {"start": 4, "end": 4})

    def test_employee_performance_ranking(self):
        records = make_generic_records(
            ["Team Member", "Tasks Completed"],
            [["Alex", "12"], ["Jordan", "18"], ["Sam", "15"]],
        )
        table = table_records_to_dataframes(records)[0]
        result = execute_query_plan(table["dataframe"], {
            "operation": "rank",
            "column": "Tasks Completed",
            "entity_column": "Team Member",
            "limit": 2,
        })
        self.assertEqual(
            [(row["Team Member"], row["Tasks Completed"]) for row in result["result"]["rows"]],
            [("Jordan", 18.0), ("Sam", 15.0)],
        )

    def test_product_revenue_group_analysis(self):
        records = make_generic_records(
            ["Product", "Category", "Units Sold", "Revenue"],
            [
                ["Widget", "Hardware", "10", "$200.00"],
                ["Gadget", "Hardware", "8", "$240.00"],
                ["Plan", "Service", "20", "$500.00"],
            ],
        )
        table = table_records_to_dataframes(records)[0]
        result = execute_query_plan(table["dataframe"], {
            "operation": "aggregate",
            "column": "Revenue",
            "group_by": "Category",
            "stat": "sum",
            "ascending": False,
            "limit": 1,
        })
        self.assertEqual(result["result"]["groups"][0], {"category": "Service", "value": 500.0})
        question_result = analyze_tables(
            "Which product generated the highest revenue?",
            records,
        )
        self.assertEqual(question_result["result"]["groups"][0]["category"], "Plan")


    def test_department_comparison(self):
        records = make_generic_records(
            ["Division", "Output"],
            [["North", "8"], ["North", "10"], ["South", "12"], ["South", "14"]],
        )
        table = table_records_to_dataframes(records)[0]
        result = execute_query_plan(table["dataframe"], {
            "operation": "compare",
            "entity_column": "Division",
            "values": ["North", "South"],
            "column": "Output",
            "stat": "mean",
        })
        self.assertEqual(
            result["result"]["groups"],
            [{"category": "North", "value": 9.0}, {"category": "South", "value": 13.0}],
        )

    def test_analysis_mode_infers_best_department(self):
        records = make_generic_records(
            ["Department", "Completed Work"],
            [["Support", "10"], ["Support", "12"], ["Engineering", "14"], ["Engineering", "16"]],
        )
        result = analyze_tables("Which department performed best?", records)
        self.assertEqual(result["result"]["groups"][0], {"category": "Engineering", "value": 15.0})

    def test_statistical_operations_skip_missing_values(self):
        records = make_generic_records(
            ["Measure", "Amount"],
            [["a", "2"], ["b", None], ["c", "4"], ["d", "6"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        expected = {
            "sum": 12.0,
            "mean": 4.0,
            "median": 4.0,
            "min": 2.0,
            "max": 6.0,
            "count": 3,
        }
        for stat, value in expected.items():
            with self.subTest(stat=stat):
                result = execute_query_plan(frame, {
                    "operation": "aggregate",
                    "column": "Amount",
                    "stat": stat,
                })
                self.assertEqual(result["result"]["value"], value)
        std = execute_query_plan(frame, {
            "operation": "aggregate",
            "column": "Amount",
            "stat": "std",
        })
        self.assertAlmostEqual(std["result"]["value"], 2.0)

    def test_numeric_parsing_supports_currency_and_decimal_comma(self):
        records = make_generic_records(
            ["Item", "Amount"],
            [["A", "€1.234,56"], ["B", "$2,000.00"], ["C", "82,4%"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        self.assertEqual(list(frame["Amount"]), [1234.56, 2000.0, 82.4])

    def test_summary_reports_missing_duplicates_and_outliers(self):
        records = make_generic_records(
            ["Group", "Value"],
            [["A", "1"], ["A", "1"], ["B", None], ["C", "1"], ["D", "100"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        result = execute_query_plan(frame, {"operation": "summary"})["result"]
        self.assertEqual(result["missing_values"]["Value"], 1)
        self.assertEqual(result["duplicate_rows"], 1)
        self.assertEqual(result["unusual_values_iqr"]["Value"], 1)

    def test_numeric_comparison_handles_multiple_metrics(self):
        records = make_generic_records(
            ["Region", "North Score", "South Score"],
            [["A", "80", "90"], ["B", "100", "70"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        result = execute_query_plan(frame, {
            "operation": "compare_columns",
            "columns": ["North Score", "South Score"],
            "stat": "mean",
        })
        self.assertEqual(
            result["result"]["columns"],
            [{"column": "North Score", "value": 90.0}, {"column": "South Score", "value": 80.0}],
        )

    def test_subject_question_compares_wide_numeric_columns(self):
        records = make_generic_records(
            ["Learner", "Maths", "Science"],
            [["A", "80", "90"], ["B", "100", "70"]],
        )
        result = analyze_tables("Which subject has the highest average?", records)
        self.assertEqual(result["operation"], "compare_columns")
        self.assertEqual(
            result["result"]["columns"],
            [{"column": "Maths", "value": 90.0}, {"column": "Science", "value": 80.0}],
        )

    def test_invalid_columns_and_operations_are_rejected(self):
        frame = table_records_to_dataframes(
            make_generic_records(["Name", "Score"], [["A", "4"]])
        )[0]["dataframe"]
        with self.assertRaisesRegex(ValueError, "Unknown column"):
            execute_query_plan(frame, {"operation": "rank", "column": "Unknown"})
        with self.assertRaisesRegex(ValueError, "Unsupported analysis operation"):
            execute_query_plan(frame, {"operation": "__import__"})
        with self.assertRaisesRegex(ValueError, "unsupported fields"):
            execute_query_plan(frame, {
                "operation": "rank",
                "column": "Score",
                "expression": "arbitrary code",
            })

    def test_empty_tables_produce_valid_empty_results(self):
        records = make_generic_records(["Name", "Value"], [])
        tables = table_records_to_dataframes(records)
        self.assertEqual(len(tables), 1)
        result = execute_query_plan(tables[0]["dataframe"], {
            "operation": "aggregate",
            "column": "Value",
            "stat": "mean",
        })
        self.assertIsNone(result["result"]["value"])
        summary = execute_query_plan(tables[0]["dataframe"], {"operation": "summary"})
        self.assertEqual(summary["result"]["row_count"], 0)

    def test_duplicate_headers_are_made_unique_and_sources_are_preserved(self):
        records = make_generic_records(
            ["Revenue", "Revenue"],
            [["10", "20"]],
            filename="quarterly.docx",
            table_name="Q1 Results",
            page=2,
        )
        table = table_records_to_dataframes(records)[0]
        self.assertEqual(list(table["dataframe"].columns), ["Revenue", "Revenue (2)"])
        self.assertEqual(table["source"]["filename"], "quarterly.docx")
        self.assertEqual(table["source"]["table_name"], "Q1 Results")
        self.assertEqual(table["source"]["page"], 2)

    def test_pdf_table_text_format_is_analyzable(self):
        record = {
            "filename": "sales.pdf",
            "page_start": 3,
            "page_end": 3,
            "chunk_text": (
                "Table 1:\n"
                "Table columns: Item | Revenue\n"
                "Item: A | Revenue: 10\n"
                "Item: B | Revenue: 20"
            ),
        }
        self.assertTrue(has_extracted_table(record))
        result = analyze_tables("What is the average revenue?", [record])
        self.assertEqual(result["result"]["value"], 15.0)
        self.assertEqual(result["source"]["page"], {"start": 3, "end": 3})
        self.assertEqual(result["source"]["table_name"], "Table 1")

    def test_pdf_table_rows_without_repeated_headers_rejoin_across_chunks(self):
        records = [
            {
                "filename": "sales.pdf",
                "page_start": 1,
                "page_end": 1,
                "chunk_text": (
                    "Table columns: Item | Revenue\n"
                    "Item: A | Revenue: 10"
                ),
            },
            {
                "filename": "sales.pdf",
                "page_start": 2,
                "page_end": 2,
                "chunk_text": "Item: B | Revenue: 20",
            },
        ]
        result = analyze_tables("What is the average revenue?", records)
        self.assertEqual(result["result"]["value"], 15.0)
        self.assertEqual(result["source"]["page"], {"start": 1, "end": 2})

    def test_different_schemas_detect_types_and_infer_general_question(self):
        employees = make_generic_records(
            ["Employee", "Completed Tasks", "Work Date"],
            [["Alex", "4", "2025-01-01"], ["Rae", "8", "2025-01-02"]],
            filename="work.docx",
        )
        products = make_generic_records(
            ["SKU", "Net Revenue"],
            [["P-1", "$100"], ["P-2", "$250"]],
            filename="sales.docx",
        )
        tables = table_records_to_dataframes(employees + products)
        self.assertEqual(tables[0]["dataframe"].attrs["column_types"]["Work Date"], "date")
        result = analyze_tables(
            "Show the top five employees by completed tasks",
            employees,
        )
        self.assertEqual(result["result"]["rows"][0]["Employee"], "Rae")
        sales_result = analyze_tables("What is the average net revenue?", products)
        self.assertEqual(sales_result["result"]["value"], 175.0)

    def test_analysis_mode_uses_python_results_and_local_ollama_for_explanation(self):
        records = make_generic_records(
            ["Employee", "Completed Tasks"],
            [["Alex", "4"], ["Rae", "8"]],
        )
        for record in records:
            record.update({"user_id": 1, "chat_id": 52})
        metadata = {str(index): row for index, row in enumerate(records)}

        class FakeLoader:
            def ensure_fresh(self):
                pass

            def get_index(self):
                return SimpleNamespace(ntotal=len(metadata))

            def get_metadata(self):
                return metadata

        class FakeOllama:
            prompt = ""

            def generate(self, prompt, **kwargs):
                self.prompt = prompt
                return "Rae completed the most tasks, with 8."

        class FakeSearcher:
            def search(self, *args, **kwargs):
                return [[0.0]], [[0]]

        ollama = FakeOllama()
        service = RAGService(
            loader=FakeLoader(),
            searcher=FakeSearcher(),
            ollama_client=ollama,
        )
        with patch("apps.RAG.retrieval.query_embedder.generate_query_embedding", return_value=[[0.0]]):
            result = run_rag_pipeline(
                "Show the top 2 employees by completed tasks",
                user_id=1,
                chat_id=52,
                config=RAGConfig(user_id=1, chat_id=52, analysis_mode=True),
                rag_service=service,
                use_memory=False,
            )
        self.assertIn("Rae completed the most tasks", result["answer"])
        self.assertIn('"Completed Tasks": 8.0', ollama.prompt)
        self.assertEqual(len(result["retrieved_chunks"]), 1)
        self.assertEqual(
            result["analysis"]["result"]["rows"][0]["Completed Tasks"],
            8.0,
        )

    def test_filter_between_and_percentage_operations(self):
        records = make_generic_records(
            ["Product", "Sales"],
            [["A", "10"], ["B", "20"], ["C", "30"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        filtered = execute_query_plan(frame, {
            "operation": "filter",
            "filters": [{"column": "Sales", "operator": "between", "value": 15, "upper": 25}],
        })
        self.assertEqual(filtered["result"]["rows"][0]["Product"], "B")
        percentages = execute_query_plan(frame, {
            "operation": "percentage",
            "column": "Sales",
        })
        self.assertAlmostEqual(percentages["result"]["rows"][0]["percentage_of_total"], 100 / 6)

    def test_date_trends_and_date_filters(self):
        records = make_generic_records(
            ["Transaction Date", "Revenue"],
            [["2025-01-01", "10"], ["2025-01-02", "20"], ["2025-01-03", "5"]],
        )
        frame = table_records_to_dataframes(records)[0]["dataframe"]
        trend = execute_query_plan(frame, {
            "operation": "trend",
            "date_column": "Transaction Date",
            "column": "Revenue",
            "stat": "sum",
        })
        self.assertEqual(len(trend["result"]["points"]), 3)
        filtered = execute_query_plan(frame, {
            "operation": "filter",
            "filters": [{
                "column": "Transaction Date",
                "operator": "between",
                "value": "2025-01-02",
                "upper": "2025-01-03",
            }],
        })
        self.assertEqual(filtered["result"]["count"], 2)
        natural_filter = analyze_tables(
            "Show transactions after 2025-01-01",
            records,
        )
        self.assertEqual(natural_filter["result"]["count"], 2)

    def test_natural_language_category_equality_filter(self):
        records = make_generic_records(
            ["Department", "Output"],
            [["Sales", "10"], ["Support", "8"]],
        )
        result = analyze_tables(
            "Show records where Department equals Support",
            records,
        )
        self.assertEqual(result["result"]["rows"][0]["Department"], "Support")
