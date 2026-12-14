//! Non-CUDA builds cannot acquire a device. Keep one shared dispatcher.
use crate::checkout_state::{Outcome, Start, Track};
pub(super) enum Device {}
impl Device {
    pub(super) fn open() -> Option<Self> {
        None
    }
    pub(super) fn prepare(&mut self, _: usize) -> Option<()> {
        match *self {}
    }
    pub(super) fn load(&mut self, _: usize, _: &[Start], _: usize) -> Option<()> {
        match *self {}
    }
    pub(super) fn load_track(&mut self, _: &Track, _: usize) -> Option<()> {
        match *self {}
    }
    pub(super) fn launch(&mut self, _: bool, _: usize, _: usize, _: usize) -> Option<()> {
        match *self {}
    }
    pub(super) fn finish(&self, _: usize) -> Option<Vec<Outcome>> {
        match *self {}
    }
}
