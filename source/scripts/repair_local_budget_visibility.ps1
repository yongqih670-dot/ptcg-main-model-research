# Grant the project user's read access to one old, closed synthetic test tree.
# Preserve bytes, owner, every existing ACE and an exact reversible ACL backup.
param([switch]$Apply, [switch]$Resume)
$ErrorActionPreference = 'Stop'
$taskRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$scopeRelative = 'runs\20261024T160800Z_bounded-checkpoint-restore_c53fb6\owned-workspace'
$scopePath = [IO.Path]::GetFullPath((Join-Path $taskRoot $scopeRelative))
if (-not $scopePath.StartsWith($taskRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Scope escaped project' }
$attemptPath = Join-Path $taskRoot 'runs\20261024T160800Z_bounded-checkpoint-restore_c53fb6\attempts.json'
$attempts = @(Get-Content -LiteralPath $attemptPath -Raw | ConvertFrom-Json)
if ($attempts.Count -ne 1 -or $attempts[0].status -ne 'completed') { throw 'Exact old synthetic job must remain terminal' }
$started = [DateTime]::UtcNow
function Fingerprint([string]$Value) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($Value))).ToLowerInvariant()
}
$trusted = @('95eaec7565eebd20d26f7a5a340d11c478e8c6938bf17d7a96cbc47eaf2f3bc4', '3b984d2c9b3e5dbc51823fc719300ea738d8d693dfb4fbdf7fa1b771b4ad0c17')
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if ((Fingerprint $identity.User.Value) -ne $trusted[1]) { throw 'Run only as the verified owner of the old sandbox test tree' }
$recipient = [Security.Principal.NTAccount]::new($env:COMPUTERNAME, 'project_user').Translate([Security.Principal.SecurityIdentifier])
if ((Fingerprint $recipient.Value) -ne $trusted[0]) { throw 'Read recipient is not the verified project user' }
$items = @((Get-Item -LiteralPath $scopePath -Force)) + @(Get-ChildItem -LiteralPath $scopePath -Force -Recurse)
if (@($items | Where-Object { -not $_.PSIsContainer }).Count -ne 75) { throw 'Readonly 75-file closed-tree inventory changed' }
$rows = @()
foreach ($item in $items) {
    if (([DateTime]::UtcNow - $started).TotalSeconds -gt 50) { throw 'Bounded local metadata repair deadline' }
    $full = [IO.Path]::GetFullPath($item.FullName)
    if ($full -ne $scopePath -and -not $full.StartsWith($scopePath + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Target escaped exact old test tree' }
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Reparse targets forbidden' }
    $acl = Get-Acl -LiteralPath $full
    $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier])
    if ((Fingerprint $owner.Value) -notin $trusted) { throw 'Nonexperiment owner' }
    if (@($acl.Access | Where-Object { $_.AccessControlType -eq 'Deny' }).Count) { throw 'Do not modify a tree with explicit deny rules' }
    $hash = if ($item.PSIsContainer) { $null } else { (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant() }
    $rows += [ordered]@{ path=$full; directory=[bool]$item.PSIsContainer; owner_sha256=(Fingerprint $owner.Value); bytes=$item.Length;
        sha256=$hash; old_sddl=$acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::Owner -bor [Security.AccessControl.AccessControlSections]::Group -bor [Security.AccessControl.AccessControlSections]::Access) }
}
function Save-NewJson([string]$Path, $Value) {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($Value | ConvertTo-Json -Depth 15) + "`n")
    $stream = [IO.FileStream]::new($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
}
$output = Join-Path $taskRoot 'research\autonomy\engineering\local-budget-read-ACL-repair-20261026'
if (Test-Path -LiteralPath $output) {
    if (-not $Resume) { throw 'Recover existing ACL transaction; never overwrite it' }
    $old = Get-Content -LiteralPath (Join-Path $output 'before.json') -Raw | ConvertFrom-Json
    if ($old.exact_scope -ne $scopeRelative -or $old.recipient_sha256 -ne $trusted[0] -or $old.rows.Count -ne $rows.Count) { throw 'Original ACL scope differs' }
    foreach ($row in $old.rows) {
        $current = @($rows | Where-Object { $_.path -eq $row.path })
        if ($current.Count -ne 1 -or $current[0].sha256 -ne $row.sha256 -or $current[0].owner_sha256 -ne $row.owner_sha256) { throw 'Original content/owner changed' }
    }
    $rows = @($old.rows)
    Save-NewJson (Join-Path $output 'DACL-only-method-review.json') ([ordered]@{ at=[DateTime]::UtcNow.ToString('o'); original_method='Set-Acl failed at first target: SeSecurityPrivilege not held; zero grant receipts';
        revised_method='icacls /grant without :r, /T, /reset, /setowner or privilege changes; exact single targets only'; primary_reference='https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls'; original_backup_preserved=$true })
} else {
    [IO.Directory]::CreateDirectory($output) | Out-Null
    Save-NewJson (Join-Path $output 'before.json') ([ordered]@{ at=[DateTime]::UtcNow.ToString('o'); exact_scope=$scopeRelative; rows=$rows; recipient_sha256=$trusted[0]; only_project_user_read_granted=$true; remote_changes=$false })
}
if (-not $Apply) { Write-Output 'Readonly ACL/byte backup saved; no permissions changed'; exit 0 }
$changed = @()
foreach ($row in $rows) {
    if (([DateTime]::UtcNow - $started).TotalSeconds -gt 60) { throw 'Bounded ACL metadata deadline; preserve per-target receipts' }
    $acl = Get-Acl -LiteralPath $row.path
    if ((Fingerprint ($acl.GetOwner([Security.Principal.SecurityIdentifier])).Value) -ne $row.owner_sha256) { throw 'Owner changed before ACL operation' }
    $permissions = if ($row.directory) { 'RX' } else { 'R' }
    $grant = '*' + $recipient.Value + ':(' + $permissions + ')'
    $commandOutput = & "$env:SystemRoot\System32\icacls.exe" $row.path /grant $grant /Q 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('Exact target DACL grant failed: ' + ($commandOutput -join ' ')) }
    $after = Get-Acl -LiteralPath $row.path
    if ((Fingerprint ($after.GetOwner([Security.Principal.SecurityIdentifier])).Value) -ne $row.owner_sha256) { throw 'Owner changed during read ACL grant' }
    if (-not $row.directory -and (Get-FileHash -LiteralPath $row.path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $row.sha256) { throw 'Original test bytes changed' }
    $changed += $row.path
    Save-NewJson (Join-Path $output ('grant-{0:d3}.json' -f $changed.Count)) ([ordered]@{ at=[DateTime]::UtcNow.ToString('o'); path=$row.path; project_user_read_only_added=$true; bytes_and_owner_unchanged=$true })
}
Save-NewJson (Join-Path $output 'result.json') ([ordered]@{ at=[DateTime]::UtcNow.ToString('o'); complete=$true; files=75; targets=$changed.Count; original_file_bytes_and_owners_unchanged=$true;
    permissions_added='Read/Synchronize; directory Traverse only; existing ACEs/inheritance unchanged'; no_remote_changes=$true; old_attempts_costs_and_stop_decisions_unchanged=$true; backup='before.json'; desktop_readback_pending=$true })
Write-Output ('Granted project-user read access on {0} exact old test objects; all75 file SHA256 unchanged.' -f $changed.Count)
