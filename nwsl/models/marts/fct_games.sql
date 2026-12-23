-- one row per game. Game attributes come from staging; result/points come from
-- int_team_games so the points rules live in one place.
with games as (
    select * from {{ ref('stg_asa_games') }}
),

home as (
    select * from {{ ref('int_team_games') }} where is_home
),

away as (
    select * from {{ ref('int_team_games') }} where not is_home
),

teams as (
    select * from {{ ref('dim_teams') }}
)

select
      g.asa_game_id
    , g.season
    , g.matchday
    , g.date_time_utc
    , g.status
    , g.knockout_game

    -- teams
    , g.asa_home_team_id
    , home_team.team_name           as home_team_name
    , home_team.team_abbreviation   as home_team_abbreviation
    , g.asa_away_team_id
    , away_team.team_name           as away_team_name
    , away_team.team_abbreviation   as away_team_abbreviation

    -- score
    , g.home_score
    , g.away_score
    , g.extra_time
    , g.penalties
    , g.home_penalties
    , g.away_penalties

    -- result / points (from int_team_games)
    , home.result                   as home_result
    , away.result                   as away_result
    , home.points                   as home_points
    , away.points                   as away_points

    -- context
    , g.asa_stadium_id
    , g.attendance
    , g.asa_home_manager_id
    , g.asa_away_manager_id
    , g.asa_referee_id
    , g.expanded_minutes

from games g
inner join home
    on home.asa_game_id = g.asa_game_id
inner join away
    on away.asa_game_id = g.asa_game_id
left join teams home_team
    on home_team.asa_team_id = g.asa_home_team_id
left join teams away_team
    on away_team.asa_team_id = g.asa_away_team_id
