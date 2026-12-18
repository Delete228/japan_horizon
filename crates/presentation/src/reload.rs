//! Desktop artwork preview. No file reads, parsing or scene assembly in the draw loop.
use super::scene::Prepared;
use jh_art::Pack;
use simulation::Track;
use std::{
    path::PathBuf,
    sync::mpsc::{self, Receiver, RecvTimeoutError, Sender},
    time::Duration,
};

pub(super) struct Update {
    pub geometry: Option<Prepared>,
    pub mips: Vec<Vec<u8>>,
}

// Texture edits leave the immutable vertex buffer and visibility index intact.
fn geometry_changed(old: &Pack, new: &Pack) -> bool {
    old.styles != new.styles || old.prop != new.prop || old.bodies != new.bodies
}

pub(super) struct Watcher {
    // Dropping these disconnects the worker whether it is waiting for a
    // frame or sleeping between polls. The worker never holds GPU resources.
    ready: Receiver<Update>,
    _lifetime: Sender<()>,
}

impl Watcher {
    pub fn start(track: &Track, mut current: Pack) -> std::io::Result<Option<Self>> {
        let Some(path) = std::env::var_os("JH_ART_DIR").filter(|p| !p.is_empty()) else {
            return Ok(None);
        };
        let root = PathBuf::from(path);
        let track = track.clone();
        // Rendezvous at most one prepared world, even when the game is suspended.
        let (send, ready) = mpsc::sync_channel(0);
        let (lifetime, stop) = mpsc::channel();
        std::thread::Builder::new()
            .name("jh-art-preview".into())
            .spawn(move || {
                let mut seen = None;
                let mut last_error = None;
                loop {
                    let update = jh_art::fingerprint(&root).and_then(|stamp| {
                        if seen == Some(stamp) {
                            return Ok(None);
                        }
                        let mut pack = jh_art::load(&root)?;
                        // An editor may have replaced the input during import.
                        if jh_art::fingerprint(&root)? != stamp {
                            return Ok(None);
                        }
                        let changed = geometry_changed(&current, &pack);
                        let matches_startup = !changed && current.mips == pack.mips;
                        seen = Some(stamp);
                        if matches_startup {
                            current.mips = Vec::new();
                            return Ok(None);
                        }
                        let geometry = changed.then(|| Prepared::new(&track, &pack));
                        let mips = std::mem::take(&mut pack.mips);
                        current = pack;
                        Ok(Some(Update { geometry, mips }))
                    });
                    match update {
                        Ok(Some(scene)) => {
                            last_error = None;
                            if send.send(scene).is_err() {
                                break;
                            }
                        }
                        Err(err) if last_error.as_ref() != Some(&err) => {
                            eprintln!("Japan Horizon | Keeping previous artwork | {err}");
                            last_error = Some(err);
                        }
                        _ => {}
                    }
                    if stop.recv_timeout(Duration::from_millis(600))
                        != Err(RecvTimeoutError::Timeout)
                    {
                        break;
                    }
                }
            })?;
        Ok(Some(Self {
            ready,
            _lifetime: lifetime,
        }))
    }

    pub fn next(&self) -> Option<Update> {
        self.ready.try_recv().ok()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn only_model_or_style_edits_need_a_new_vertex_buffer() {
        let original = crate::baked();
        let mut edit = crate::baked();
        edit.mips[0][(4 * jh_art::SIZE.pow(2)) as usize] ^= 1;
        assert!(!super::geometry_changed(&original, &edit));
        edit.styles[0].walls[0] ^= 1;
        assert!(super::geometry_changed(&original, &edit));
        edit.styles = original.styles;
        edit.prop[0].uv[0] += 0.2;
        assert!(super::geometry_changed(&original, &edit));
        edit.prop.clone_from(&original.prop);
        edit.bodies[0].push(edit.prop[0]);
        assert!(super::geometry_changed(&original, &edit));
    }
}
