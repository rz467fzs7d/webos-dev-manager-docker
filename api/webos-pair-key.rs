use ares_connection_lib::DeviceSetupManager;
use ares_device_lib::DeviceManager;
use std::io::{self, Read, Write};

fn main() -> Result<(), &'static str> {
    let address = std::env::args().nth(1).ok_or("missing device address")?;
    let mut passphrase = String::new();
    io::stdin().take(64).read_to_string(&mut passphrase)
        .map_err(|_| "cannot read pairing code")?;
    let key = DeviceManager::default().novacom_getkey(&address, &passphrase)
        .map_err(|_| "could not fetch or unlock developer key")?;
    io::stdout().write_all(key.as_bytes()).map_err(|_| "cannot return key")
}
