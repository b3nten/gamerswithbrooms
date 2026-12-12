use super::*;

fn playing() -> Room {
    let mut room = Room::new(
        Settings {
            map: map::Map::Lake,
            practice: false,
            rocks: 6,
            ends: 5,
            guard: 2,
            tick: true,
        },
        "Host".into(),
    );
    room.joined = true;
    for seat in 0..2 {
        room.players[seat].connection = Some(mpsc::channel(4).0);
        room.input(seat, Input::Ready);
    }
    room
}

#[test]
fn practice_is_private_untimed_and_streams_both_colors_to_one_player() {
    let mut rooms = HashMap::new();
    let (host, mut packets) = mpsc::channel(8);
    let create = serde_json::from_value(json!({
        "type":"create", "name":"Solo", "practice":true,
        "rocks":6, "ends":5, "guard":2, "tick":true
    }))
    .unwrap();
    let (code, seat) = enter(&mut rooms, create, &host).unwrap();
    assert_eq!(seat, 0);
    let join = Input::Join {
        code: code.clone(),
        name: "Guest".into(),
    };
    assert!(enter(&mut rooms, join, &host).is_err());
    let room = rooms.get_mut(&code).unwrap();
    let add = |revision| Input::Edit {
        edit: PracticeEdit::Add {
            team: 0,
            x: 1.,
            z: 15.,
        },
        revision,
    };
    room.input(0, add(0));
    assert!(room.game.stones.is_empty());
    room.input(0, Input::Ready);
    assert!(room.started);
    for _ in 0..20000 {
        assert!(room.advance());
    }
    assert_eq!(room.game.winner, None);
    assert_eq!(room.revision, 0);
    room.input(1, add(0));
    room.input(0, add(1));
    assert!(room.game.stones.is_empty());
    room.input(0, add(0));
    for (revision, team) in [(0, 1), (1, 0)] {
        room.input(
            0,
            Input::Edit {
                edit: PracticeEdit::Color { team },
                revision,
            },
        );
        room.input(
            0,
            Input::Throw {
                speed: 1.,
                angle: 0.,
                clockwise: true,
                revision,
            },
        );
        assert!(room.game.moving);
        assert_eq!(room.game.stones.last().unwrap().team, team);
        room.publish(&code);
        room.input(
            0,
            Input::Sweep {
                brush: None,
                dx: 1.,
                dy: 0.,
                revision,
            },
        );
        room.advance();
        assert_eq!(room.sweep, (1., 0.));
        room.publish(&code);
        for _ in 0..100 {
            room.advance();
        }
        assert_eq!(room.revision, revision + 1);
        assert_eq!(room.game.stones.len(), 1);
    }
    let mut motion = false;
    while let Ok(packet) = packets.try_recv() {
        motion |= packet.contains("positions");
    }
    assert!(motion);
    let mut regular = playing();
    regular.input(regular.game.turn as usize, add(0));
    assert!(regular.game.stones.is_empty());
}

#[test]
fn clock_burns_one_rock_then_forfeits_on_repeat() {
    let mut room = playing();
    let first = room.game.turn;
    for _ in 0..899 {
        room.advance();
    }
    assert_eq!(room.game.shot, 0);
    room.advance();
    assert_eq!(room.game.shot, 1);
    assert_eq!(room.game.turn, 1 - first);
    for _ in 0..1800 {
        room.advance();
    }
    assert_eq!(room.game.winner, Some(1 - first));
}

#[test]
fn disconnected_clock_pauses_and_grace_is_cumulative() {
    let mut room = playing();
    let connection = room.players[0].connection.take();
    for _ in 0..900 {
        room.advance();
    }
    assert_eq!(room.clock, 900);
    room.players[0].connection = connection;
    room.advance();
    assert_eq!(room.clock, 899);
    room.players[0].connection = None;
    for _ in 0..900 {
        room.advance();
    }
    assert_eq!(room.game.winner, Some(1));
}

#[test]
fn aim_is_owned_by_the_shooter_and_follows_the_turn() {
    let mut room = playing();
    let seat = room.game.turn as usize;
    let (tx, mut rx) = mpsc::channel(4);
    room.players[1 - seat].connection = Some(tx);
    let (shooter, _inbox) = mpsc::channel(4);
    room.players[seat].connection = Some(shooter);
    let target = [1.25, 16.];
    let aim = |target, revision| Input::Aim { target, revision };
    room.input(1 - seat, aim(target, 0));
    room.input(seat, aim(target, 1));
    room.input(seat, aim([3., 16.], 0));
    assert!(room.players.iter().all(|p| p.aim == [0., physics::TEE]));
    room.input(seat, aim(target, 0));
    let mut published = |room: &mut Room| {
        room.publish("ROOM");
        let packet: serde_json::Value = serde_json::from_str(&rx.try_recv().unwrap()).unwrap();
        packet["aim"].clone()
    };
    assert_eq!(published(&mut room), json!(target));
    room.clock = 1;
    room.advance();
    assert_eq!(published(&mut room), json!([0., physics::TEE]));
    room.clock = 1;
    room.advance();
    assert_eq!(published(&mut room), json!(target));
}

#[test]
fn only_current_shooter_can_deliver_or_sweep() {
    let mut room = playing();
    let seat = room.game.turn as usize;
    let shot = |revision| Input::Throw {
        speed: 4.8,
        angle: 0.,
        clockwise: true,
        revision,
    };
    room.input(1 - seat, shot(0));
    room.input(seat, shot(1));
    assert!(!room.game.moving);
    room.input(seat, shot(0));
    assert!(room.game.moving);
    room.input(
        1 - seat,
        Input::Sweep {
            brush: None,
            dx: 1.,
            dy: 1.,
            revision: 0,
        },
    );
    assert!(room.stroke.is_none());
    room.input(
        seat,
        Input::Sweep {
            brush: None,
            dx: 1.,
            dy: 1.,
            revision: 0,
        },
    );
    room.advance();
    assert_eq!(room.sweep, sweeping(1., 1.));
}

#[test]
fn tuning_accepts_inclusive_bounds_and_rejects_invalid_changes_atomically() {
    let min = Tuning {
        drag: 0.15,
        curl: 0.,
        carry: 0.,
        steering: 0.,
    };
    let max = Tuning {
        drag: 0.6,
        curl: 0.3,
        carry: 0.5,
        steering: 1.,
    };
    let mut room = playing();
    let tune = |tuning| Input::Tune {
        tuning,
        revision: 0,
    };
    for tuning in [min, max] {
        room.input(0, tune(tuning));
        assert_eq!(room.game.tuning, tuning);
    }
    room.dirty = false;
    let mut reject = |tuning| {
        room.input(0, tune(tuning));
        assert_eq!(room.game.tuning, max);
        assert!(!room.dirty);
    };
    for drag in [0.149, 0.601, f32::NAN] {
        reject(Tuning { drag, ..min });
    }
    for curl in [-0.01, 0.301, f32::INFINITY] {
        reject(Tuning { curl, ..min });
    }
    for carry in [-0.01, 0.501, f32::NAN] {
        reject(Tuning { carry, ..min });
    }
    for steering in [-0.01, 1.01, f32::NEG_INFINITY] {
        reject(Tuning { steering, ..min });
    }
}

#[test]
fn only_host_can_tune_between_shots_on_the_current_revision() {
    let mut room = playing();
    room.game.turn = 1;
    room.clock = 100;
    room.revision = 1;
    room.dirty = false;
    let tuning = Tuning {
        drag: 0.4,
        ..Tuning::default()
    };
    let tune = |revision| Input::Tune { tuning, revision };
    room.input(1, tune(1));
    room.input(0, tune(0));
    assert!(!room.dirty);
    assert_eq!(room.game.tuning, Tuning::default());
    room.input(0, tune(1));
    assert_eq!(room.game.tuning, tuning);
    assert!(room.dirty);
    assert_eq!((room.clock, room.revision, room.game.turn), (100, 1, 1));
    assert!(room.game.throw(0., 0.1, false));
    let reset = |revision| Input::Tune {
        tuning: Tuning::default(),
        revision,
    };
    room.input(0, reset(1));
    assert_eq!(room.game.tuning, tuning);
    for _ in 0..10 {
        room.advance();
    }
    assert_eq!(room.revision, 2);
    assert_eq!(room.game.tuning, tuning);
    room.input(1, Input::Forfeit);
    room.input(0, reset(2));
    assert_eq!(room.game.tuning, tuning);
}

#[test]
fn both_players_receive_tuning_and_live_sweep_telemetry() {
    let mut room = playing();
    let mut channels = room.players.each_mut().map(|player| {
        let (tx, rx) = mpsc::channel(4);
        player.connection = Some(tx);
        rx
    });
    let receive = |rx: &mut mpsc::Receiver<String>| {
        serde_json::from_str::<serde_json::Value>(&rx.try_recv().unwrap()).unwrap()
    };
    room.dirty = false;
    room.age = 1;
    let input = serde_json::from_value(json!({
        "type": "tune",
        "revision": 0,
        "tuning": {"drag": 0.25, "curl": 0.1, "carry": 0.4, "steering": 0.5},
    }))
    .unwrap();
    room.input(0, input);
    room.publish("ROOM");
    for channel in &mut channels {
        let state = receive(channel);
        assert_eq!(
            serde_json::from_value::<Tuning>(state["game"]["tuning"].clone()).unwrap(),
            room.game.tuning
        );
        assert_eq!(state["game"]["telemetry"], json!(Telemetry::default()));
    }
    let seat = room.game.turn as usize;
    room.input(
        seat,
        Input::Throw {
            angle: 0.,
            speed: 4.,
            clockwise: false,
            revision: 0,
        },
    );
    room.advance();
    room.publish("ROOM");
    for channel in &mut channels {
        let state = receive(channel);
        assert_eq!(
            serde_json::from_value::<Telemetry>(state["game"]["telemetry"].clone()).unwrap(),
            room.game.telemetry
        );
    }
    room.input(
        seat,
        Input::Sweep {
            brush: Some([0.125, -0.125, 0.75]),
            dx: 1.,
            dy: 1.,
            revision: 0,
        },
    );
    room.advance();
    room.publish("ROOM");
    for channel in &mut channels {
        let packet = receive(channel);
        assert_eq!(packet["brush"], json!([0.125, -0.125, 0.75]));
        assert_eq!(packet["positions"][0].as_array().unwrap().len(), 4);
        let motion: Telemetry = serde_json::from_value(packet["telemetry"].clone()).unwrap();
        assert_eq!(motion, room.game.telemetry);
        assert!((motion.drag_reduction - 0.10).abs() < 1e-6);
        assert!(motion.sweep_curl > 0. && motion.curl_rate < 0.);
    }
    room.advance();
    assert!((room.game.telemetry.drag_reduction - 0.10 * 0.65).abs() < 1e-6);
    for _ in 0..3 {
        room.advance();
    }
    room.publish("ROOM");
    for channel in &mut channels {
        assert!(receive(channel)["brush"].is_null());
    }
}

#[test]
fn diagonal_sweeping_is_symmetric_and_peaks_at_45_degrees() {
    let carry = Tuning::default().carry;
    assert_eq!(carry * sweeping(1., 0.).0, 0.20);
    assert!((carry * sweeping(1., 1.).0 - 0.05).abs() < 1e-6);
    assert!((sweeping(1., 1.).1 - 1.).abs() < 1e-6);
    assert_eq!(sweeping(1., 0.), (1., 0.));
    assert_eq!(sweeping(0., 1.), (1., 0.));
    assert_eq!(sweeping(-1., -1.), sweeping(1., 1.));
    assert!(sweeping(1., 1.).1 > sweeping(1., 0.5).1);
    assert!(sweeping(-1., 1.).1 < 0.);
}

#[test]
fn invites_are_single_use_and_reconnect_replaces_the_old_socket() {
    let rooms = Rooms::default();
    let (host, mut messages) = mpsc::channel(4);
    let mut identity = None;
    let create = serde_json::from_value(json!({
        "type":"create", "name":"Host", "practice":false,
        "rocks":6, "ends":5, "guard":2, "tick":true
    }))
    .unwrap();
    receive(&rooms, &mut identity, &host, create);
    let code = identity.as_ref().unwrap().0.clone();
    let welcome: serde_json::Value = serde_json::from_str(&messages.try_recv().unwrap()).unwrap();
    let join = || Input::Join {
        code: code.clone(),
        name: "Guest".into(),
    };
    let (guest, _guest_messages) = mpsc::channel(4);
    receive(&rooms, &mut None, &guest, join());
    let (replacement, mut replies) = mpsc::channel(4);
    let mut second = None;
    receive(&rooms, &mut second, &replacement, join());
    assert!(second.is_none());
    assert!(replies.try_recv().unwrap().contains("full"));
    receive(
        &rooms,
        &mut second,
        &replacement,
        Input::Resume {
            code: code.clone(),
            token: "wrong".into(),
        },
    );
    assert!(second.is_none());
    receive(
        &rooms,
        &mut second,
        &replacement,
        Input::Resume {
            code: code.clone(),
            token: welcome["token"].as_str().unwrap().into(),
        },
    );
    assert_eq!(identity, second);
    receive(&rooms, &mut identity, &host, Input::Forfeit);
    assert_eq!(rooms.lock().unwrap()[&code].game.winner, None);
    receive(&rooms, &mut second, &replacement, Input::Forfeit);
    assert_eq!(rooms.lock().unwrap()[&code].game.winner, Some(1));
}

#[test]
fn host_map_reaches_both_players_and_defaults_to_lake() {
    let mut settings =
        json!({"type":"create","name":"Host","rocks":6,"ends":5,"guard":2,"tick":true});
    let Input::Create {
        settings: legacy, ..
    } = serde_json::from_value(settings.clone()).unwrap()
    else {
        panic!()
    };
    assert_eq!(legacy.map, map::Map::Lake);
    for map in [
        "lake", "mars", "nyc", "desert", "kyoto", "alps", "rome", "atlantis", "eclipse",
    ] {
        settings["map"] = json!(map);
        let mut rooms = HashMap::new();
        let (host, mut received) = mpsc::channel(4);
        let (guest, mut joined) = mpsc::channel(4);
        let (code, _) = enter(
            &mut rooms,
            serde_json::from_value(settings.clone()).unwrap(),
            &host,
        )
        .unwrap();
        enter(
            &mut rooms,
            Input::Join {
                code: code.clone(),
                name: "Guest".into(),
            },
            &guest,
        )
        .unwrap();
        rooms.get_mut(&code).unwrap().publish(&code);
        for packets in [&mut received, &mut joined] {
            packets.try_recv().unwrap(); // Welcome token
            let state: serde_json::Value =
                serde_json::from_str(&packets.try_recv().unwrap()).unwrap();
            assert_eq!(state["map"], map);
        }
    }
    settings["map"] = json!("unknown");
    assert!(serde_json::from_value::<Input>(settings).is_err());
}
