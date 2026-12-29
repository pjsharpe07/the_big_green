WITH goals_added AS (
    SELECT
        player_id AS asa_player_id
        , team_id AS asa_team_id
        , CAST(season_name AS INT) AS season
        , general_position
        , minutes_played AS asa_gplus_minutes
        , UNNEST(data) AS action_type_data
    FROM {{ source('asa', 'player_goals_added') }}
    WHERE competition = '{{ var("competition") }}'
)

SELECT
    goals_added.asa_player_id
    , goals_added.asa_team_id
    , goals_added.season
    -- position for this season; can differ from dim_players
    , goals_added.general_position
    , goals_added.asa_gplus_minutes
    , LOWER(action_type_data.action_type) AS action_type
    , action_type_data.goals_added_raw
    , action_type_data.goals_added_above_avg
    , action_type_data.count_actions
FROM goals_added
