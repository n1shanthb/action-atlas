// SPDX-License-Identifier: Apache-2.0

package migrations_test

import (
	"database/sql"
	"testing"

	"github.com/xataio/pgroll/pkg/migrations"
	"github.com/xataio/pgroll/pkg/roll"
)

func TestRewriteCheckExpressionSubstringRegression(t *testing.T) {
	t.Parallel()

	ExecuteTests(t, TestCases{
		{
			name: "alter column type when check constraint references another column containing column name as suffix",
			migrations: []migrations.Migration{
				{
					Name: "01_add_table",
					Operations: migrations.Operations{
						&migrations.OpRawSQL{
							Up: `CREATE TABLE t (id int NOT NULL PRIMARY KEY, user_id int NOT NULL, CONSTRAINT chk CHECK (id > 0 AND user_id > 0))`,
						},
					},
				},
				{
					Name: "02_alter_id_type",
					Operations: migrations.Operations{
						&migrations.OpAlterColumn{
							Table:  "t",
							Column: "id",
							Type:   ptr("bigint"),
							Up:     "id::bigint",
							Down:   "id::int",
						},
					},
				},
			},
			afterStart: func(t *testing.T, db *sql.DB, schema string) {
				newVersionSchema := roll.VersionedSchemaName(schema, "02_alter_id_type")
				ColumnMustExist(t, db, schema, "t", migrations.TemporaryName("id"))
				ColumnMustHaveType(t, db, newVersionSchema, "t", "id", "bigint")
			},
			afterComplete: func(t *testing.T, db *sql.DB, schema string) {
				ColumnMustHaveType(t, db, schema, "t", "id", "bigint")
			},
		},
	})
}
