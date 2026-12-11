// SPDX-License-Identifier: Apache-2.0

package migrations_test

import (
	"context"
	"database/sql"
	"os"
	"testing"

	"github.com/stretchr/testify/require"
	"github.com/xataio/pgroll/pkg/migrations"
	"github.com/xataio/pgroll/pkg/state"
)

func TestVerifyDiscoveredDefects(t *testing.T) {
	t.Parallel()

	t.Run("duplicateDefault_unquoted_mixed_case_column", func(t *testing.T) {
		ExecuteTests(t, TestCases{
			{
				name: "alter column with default on mixed-case column",
				migrations: []migrations.Migration{
					{
						Name: "01_add_table",
						Operations: migrations.Operations{
							&migrations.OpRawSQL{
								Up: `CREATE TABLE items (id int PRIMARY KEY, "UserVal" text DEFAULT 'abc')`,
							},
						},
					},
					{
						Name: "02_alter_mixed_case",
						Operations: migrations.Operations{
							&migrations.OpAlterColumn{
								Table:  "items",
								Column: "UserVal",
								Type:   ptr("varchar(32)"),
								Up:     `"UserVal"::varchar(32)`,
								Down:   `"UserVal"::text`,
							},
						},
					},
				},
			},
		})
	})

	t.Run("dropTable_unquoted_mixed_case_table", func(t *testing.T) {
		ExecuteTests(t, TestCases{
			{
				name: "drop mixed-case table leaves original table behind in postgres",
				migrations: []migrations.Migration{
					{
						Name: "01_create_mixed_table",
						Operations: migrations.Operations{
							&migrations.OpRawSQL{
								Up: `CREATE TABLE "MixedUsers" (id int PRIMARY KEY)`,
							},
						},
					},
					{
						Name: "02_drop_mixed_table",
						Operations: migrations.Operations{
							&migrations.OpDropTable{
								Name: "MixedUsers",
							},
						},
					},
				},
				afterStart: func(t *testing.T, db *sql.DB, schema string) {
					var exists bool
					err := db.QueryRow(`SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = $1 AND table_name = 'MixedUsers')`, schema).Scan(&exists)
					require.NoError(t, err)
					require.False(t, exists, `"MixedUsers" should have been renamed to _pgroll_del_MixedUsers, but was left behind due to unquoted ALTER TABLE IF EXISTS`)
				},
			},
		})
	})

	t.Run("only_one_active_index_allows_two_active_migrations", func(t *testing.T) {
		ctx := context.Background()
		st, err := state.New(ctx, os.Getenv("PGROLL_LOCAL_TEST_DSN"), "pgroll_test_active")
		require.NoError(t, err)
		defer st.Close()
		require.NoError(t, st.Init(ctx))
		// Attempt to start two different migrations concurrently in the same schema
		_, err = st.Start(ctx, "app_schema", &migrations.Migration{Name: "m1"})
		require.NoError(t, err)
		_, err = st.Start(ctx, "app_schema", &migrations.Migration{Name: "m2"})
		require.Error(t, err, "only_one_active index should reject a second active migration in the same schema")
	})
}
