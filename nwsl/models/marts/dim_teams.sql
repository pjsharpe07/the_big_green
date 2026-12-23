-- no intermediate step: nothing to reshape or derive for teams yet
select
      asa_team_id
    , team_name
    , team_short_name
    , team_abbreviation
from {{ ref('stg_asa_teams') }}
