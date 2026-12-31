# Small test copy of Category Master rows (shape matches the generated data exactly).
# Real-data tests (all 30 rows from the official CSV) run in tests/integration via pytest.
package takrar.fixtures

categories := {
	"C001": {"responsible_department_id": "D001", "sla_days": 5, "sensitive": false, "identity_hiding": false, "auto_resolution_allowed": true},
	"C010": {"responsible_department_id": "D007", "sla_days": 1, "sensitive": true, "identity_hiding": true, "auto_resolution_allowed": false},
	"C099": {"responsible_department_id": "D002", "sla_days": 3, "sensitive": false, "identity_hiding": false, "auto_resolution_allowed": false},
	"C098": {"responsible_department_id": "D002", "sla_days": 3, "sensitive": false, "identity_hiding": true, "auto_resolution_allowed": true},
}
