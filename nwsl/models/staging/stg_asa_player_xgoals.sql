SELECT
    player_id AS asa_player_id
    , CAST(season_name AS INT) AS season
    , team_id AS asa_team_id
    , minutes_played
    -- position for this season; can differ from dim_players
    , general_position
    -- misc.
    , points_added
    , xpoints_added
    , xplace
    -- passes / assists
    , key_passes
    , primary_assists
    , xassists
    , primary_assists_minus_xassists
    -- shots/goals
    , shots
    , shots_on_target
    , goals
    , xgoals
    , goals_minus_xgoals
    -- combined
    , goals_plus_primary_assists
    , xgoals_plus_xassists
FROM {{ source('asa', 'player_xgoals') }}
WHERE competition = '{{ var("competition") }}'
