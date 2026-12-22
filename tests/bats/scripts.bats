#!/usr/bin/env bats
setup() {
  ROOT="$BATS_TEST_DIRNAME/../.."; PLUGINS="$ROOT/observability/nagios/plugins"; DIR="$(mktemp -d)"
}
teardown() { rm -rf "$DIR"; }

@test "disk_cleanup : la simulation ne modifie rien" {
  touch -d '5 days ago' "$DIR/a.log"
  run "$ROOT/scripts/disk_cleanup.sh" "$DIR"
  [ "$status" -eq 0 ]; [ -f "$DIR/a.log" ]; [ ! -f "$DIR/a.log.gz" ]
}
@test "disk_cleanup --apply : compresse, supprime l'ancien, garde le récent" {
  touch -d '5 days ago' "$DIR/avec espace.log"; touch -d '40 days ago' "$DIR/vieux.log.gz"; touch "$DIR/neuf.log" "$DIR/data.csv"
  run "$ROOT/scripts/disk_cleanup.sh" "$DIR" --apply
  [ "$status" -eq 0 ]; [ -f "$DIR/avec espace.log.gz" ]; [ ! -f "$DIR/vieux.log.gz" ]; [ -f "$DIR/neuf.log" ]; [ -f "$DIR/data.csv" ]
}
@test "disk_cleanup : refuse un dossier système, même via un lien" {
  ln -s /etc "$DIR/lien"
  run "$ROOT/scripts/disk_cleanup.sh" "$DIR/lien" --apply
  [ "$status" -ne 0 ]; [[ "$output" == *"protégé"* ]]
}
@test "check_backup_age : OK, WARNING, CRITICAL, UNKNOWN" {
  run "$PLUGINS/check_backup_age.sh" "$DIR" 26 50; [ "$status" -eq 2 ]
  echo x >"$DIR/titan-1.dump"; run "$PLUGINS/check_backup_age.sh" "$DIR" 26 50; [ "$status" -eq 0 ]
  touch -d '30 hours ago' "$DIR/titan-1.dump"; run "$PLUGINS/check_backup_age.sh" "$DIR" 26 50; [ "$status" -eq 1 ]
  run "$PLUGINS/check_backup_age.sh" /inexistant; [ "$status" -eq 3 ]
}
@test "check_titan_api : service absent = CRITICAL, mauvais usage = UNKNOWN" {
  run "$PLUGINS/check_titan_api.sh" http://127.0.0.1:9 100 200; [ "$status" -eq 2 ]
  run "$PLUGINS/check_titan_api.sh"; [ "$status" -eq 3 ]
}
@test "check_prometheus : injoignable ou mal appelé = UNKNOWN" {
  run "$PLUGINS/check_prometheus.py" --url http://127.0.0.1:9 --query up --warning 1 --critical 2; [ "$status" -eq 3 ]
  run "$PLUGINS/check_prometheus.py"; [ "$status" -eq 3 ]
}
@test "restore_test : refuse une sauvegarde corrompue" {
  echo bon >"$DIR/t.dump"; (cd "$DIR" && sha256sum t.dump >t.dump.sha256); echo mauvais >"$DIR/t.dump"
  run "$ROOT/scripts/restore_test.sh" "$DIR/t.dump"; [ "$status" -ne 0 ]; [[ "$output" == *"corrompue"* ]]
}
@test "init_env : génère des secrets et n'écrase rien" {
  mkdir -p "$DIR/p/scripts"; cp "$ROOT/scripts/lib.sh" "$ROOT/scripts/init_env.sh" "$DIR/p/scripts"; cp "$ROOT/.env.example" "$DIR/p"
  run "$DIR/p/scripts/init_env.sh"; [ "$status" -eq 0 ]; ! grep -q __GENERATE__ "$DIR/p/.env"
  [ "$(stat -c %a "$DIR/p/.env")" = 600 ]; before="$(cat "$DIR/p/.env")"
  run "$DIR/p/scripts/init_env.sh"; [ "$(cat "$DIR/p/.env")" = "$before" ]
}
