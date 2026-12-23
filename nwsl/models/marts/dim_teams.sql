-- no intermediate step: nothing to reshape or derive for teams yet
SELECT
    asa_team_id
    , team_name
    , team_short_name
    , team_abbreviation
FROM {{ ref('stg_asa_teams') }}
