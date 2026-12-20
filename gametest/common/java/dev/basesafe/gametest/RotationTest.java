package dev.basesafe.gametest;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.lang.reflect.Field;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Properties;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.zip.ZipFile;

import com.mojang.blaze3d.platform.InputConstants;
import com.sun.net.httpserver.HttpServer;
import it.unimi.dsi.fastutil.booleans.BooleanConsumer;

import net.minecraft.client.gui.screens.ConfirmScreen;
import net.minecraft.client.gui.screens.worldselection.WorldCreationUiState;
import net.minecraft.core.BlockPos;
import net.minecraft.server.packs.repository.Pack;
import net.minecraft.server.packs.repository.PackRepository;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

import net.fabricmc.fabric.api.client.gametest.v1.FabricClientGameTest;
import net.fabricmc.fabric.api.client.gametest.v1.context.ClientGameTestContext;
import net.fabricmc.fabric.api.client.gametest.v1.context.TestSingleplayerContext;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;

/**
 * Runs inside the real Minecraft client and checks the BaseSafe pack:
 * <ol>
 * <li>without the pack, grass, sand and stone pick a different model depending on where they are;</li>
 * <li>the game accepts the pack for this version, and with it every block in the pack uses the same
 * model at every position and none is missing;</li>
 * <li>a dedicated server can send it as the server resource pack (through a redirect, like a GitHub
 * release link) and the player who joins ends up protected.</li>
 * </ol>
 * Screenshots of the same patch of ground are saved before and after, with and without arrow
 * textures that make each block's rotation easy to see.
 */
@SuppressWarnings("UnstableApiUsage")
public class RotationTest implements FabricClientGameTest {
	private static final int Y = 150;
	private static final List<BlockPos> POSITIONS = new ArrayList<>();
	private static final AtomicBoolean ACCEPT_SERVER_PACK = new AtomicBoolean();
	private static final AtomicBoolean PROMPTED = new AtomicBoolean();

	static {
		for (int x = -8; x < 8; x++) {
			for (int z = -8; z < 8; z++) {
				POSITIONS.add(new BlockPos(x * 7 + 3, 64 + (x & 3), z * 5 - 11));
			}
		}
	}

	@Override
	public void runTest(ClientGameTestContext context) {
		Path pack = Path.of(System.getenv().getOrDefault("BASESAFE_PACK", "")).toAbsolutePath();
		if (!Files.isRegularFile(pack)) {
			throw new AssertionError("Set BASESAFE_PACK to the pack zip, got: " + pack);
		}
		List<String> blocks = blocksIn(pack);
		log("Minecraft " + GameImpl.VERSION + ", pack " + pack.getFileName() + " fixes " + blocks.size() + " blocks");
		context.runOnClient(mc -> answerServerPackPrompts());
		String packId = installPack(context, pack);

		try (TestSingleplayerContext world = context.worldBuilder()
				.adjustSettings(creator -> creator.setGameMode(WorldCreationUiState.SelectedGameMode.CREATIVE))
				.create()) {
			context.getInput().resizeWindow(1280, 720);
			buildScene(world);
			GameImpl.waitForChunks(world);
			context.getInput().pressKey(InputConstants.KEY_F1); // hide the hotbar
			context.waitTicks(20);
			context.takeScreenshot("1-vanilla");

			int changing = context.computeOnClient(mc -> {
				int n = 0;
				for (Block block : List.of(Blocks.GRASS_BLOCK, Blocks.SAND, Blocks.STONE)) {
					int models = GameImpl.distinctModels(mc, block.defaultBlockState(), POSITIONS);
					log("vanilla " + GameImpl.name(block) + ": " + models + " different models");
					if (models > 1) n++;
				}
				return n;
			});
			if (changing != 3) {
				throw new AssertionError("Expected vanilla grass, sand and stone to change with position, only " + changing + " did");
			}

			String arrows = installDemoPack(context);
			setPack(context, arrows, true);
			GameImpl.waitForChunks(world);
			context.waitTicks(20);
			context.takeScreenshot("2-vanilla-arrows");

			setPack(context, packId, true);
			GameImpl.waitForChunks(world);
			context.waitTicks(20);
			context.takeScreenshot("3-basesafe-arrows");

			setPack(context, arrows, false);
			GameImpl.waitForChunks(world);
			context.waitTicks(20);
			context.takeScreenshot("4-basesafe");

			List<String> problems = context.computeOnClient(mc -> {
				List<String> bad = new ArrayList<>();
				int states = 0;
				int blocksHere = 0;
				for (String name : blocks) {
					Block block = GameImpl.block(name);
					if (block == Blocks.AIR) {
						continue; // the pack also has blocks from newer versions
					}
					blocksHere++;
					for (BlockState state : block.getStateDefinition().getPossibleStates()) {
						states++;
						if (GameImpl.missing(mc, state)) {
							bad.add(state + " has no model");
						} else if (GameImpl.distinctModels(mc, state, POSITIONS) != 1) {
							bad.add(state + " still changes with position");
						}
					}
				}
				log("checked " + states + " block states of " + blocksHere + " blocks with the pack");
				return bad;
			});
			if (!problems.isEmpty()) {
				throw new AssertionError(String.join("\n", problems));
			}
			log("PASS: every block in the pack looks the same at every position");

			setPack(context, packId, false);
			if (context.computeOnClient(mc -> GameImpl.distinctModels(mc, Blocks.GRASS_BLOCK.defaultBlockState(), POSITIONS)) == 1) {
				throw new AssertionError("Grass should rotate again once the pack is turned off");
			}
		}

		serverPushTest(context, pack);
	}

	/**
	 * A dedicated server sends the pack as its server resource pack (through a redirect,
	 * like a GitHub release link) and the joining player ends up protected.
	 */
	private static void serverPushTest(ClientGameTestContext context, Path pack) {
		byte[] zip;
		HttpServer http;
		try {
			zip = Files.readAllBytes(pack);
			http = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
		} catch (IOException e) {
			throw new UncheckedIOException(e);
		}
		http.createContext("/latest/BaseSafe.zip", exchange -> {
			exchange.getResponseHeaders().add("Location", "/files/BaseSafe.zip");
			exchange.sendResponseHeaders(302, -1);
			exchange.close();
		});
		http.createContext("/files/BaseSafe.zip", exchange -> {
			exchange.getResponseHeaders().add("Content-Type", "application/zip");
			exchange.sendResponseHeaders(200, zip.length);
			exchange.getResponseBody().write(zip);
			exchange.close();
		});
		http.start();
		try {
			String url = "http://127.0.0.1:" + http.getAddress().getPort() + "/latest/BaseSafe.zip";
			Properties props = new Properties();
			props.setProperty("resource-pack", url);
			props.setProperty("resource-pack-sha1", sha1(zip));
			props.setProperty("require-resource-pack", "false");
			// The prompt is a JSON text component, so plain text needs quotes.
			props.setProperty("resource-pack-prompt", "\"This server hides your base from screenshots\"");
			ACCEPT_SERVER_PACK.set(true);
			try (var server = context.worldBuilder().createServer(props); var connection = server.connect()) {
				if (!PROMPTED.get()) {
					throw new AssertionError("The game never asked about the server pack");
				}
				log("joined a server that sends " + url + " and said yes to the pack");
				context.waitFor(mc -> !GameImpl.loading(mc)
						&& GameImpl.distinctModels(mc, Blocks.GRASS_BLOCK.defaultBlockState(), POSITIONS) == 1
						&& GameImpl.distinctModels(mc, Blocks.SAND.defaultBlockState(), POSITIONS) == 1, 20 * 120);
				GameImpl.waitForChunks(connection);
				context.takeScreenshot("5-on-server");
				log("PASS: the server pack was downloaded and applied");
			}
		} finally {
			ACCEPT_SERVER_PACK.set(false);
			http.stop(0);
		}
	}

	/** Says yes to the "use this server's resource pack?" question, like a player would. */
	private static void answerServerPackPrompts() {
		ScreenEvents.AFTER_INIT.register((client, screen, width, height) -> {
			if (ACCEPT_SERVER_PACK.get() && screen instanceof ConfirmScreen confirm) {
				PROMPTED.set(true);
				client.execute(() -> {
					try {
						Field callback = ConfirmScreen.class.getDeclaredField("callback");
						callback.setAccessible(true);
						((BooleanConsumer) callback.get(confirm)).accept(true);
					} catch (ReflectiveOperationException e) {
						throw new IllegalStateException(e);
					}
				});
			}
		});
	}

	private static List<String> blocksIn(Path pack) {
		Set<String> names = new TreeSet<>();
		try (ZipFile zip = new ZipFile(pack.toFile())) {
			zip.stream().map(e -> e.getName())
					.filter(n -> n.contains("assets/minecraft/blockstates/") && n.endsWith(".json"))
					.map(n -> n.substring(n.lastIndexOf('/') + 1, n.length() - 5))
					.forEach(names::add);
		} catch (IOException e) {
			throw new UncheckedIOException(e);
		}
		if (names.isEmpty()) {
			throw new AssertionError("The pack has no blockstates");
		}
		return new ArrayList<>(names);
	}

	private static void buildScene(TestSingleplayerContext world) {
		var server = world.getServer();
		server.runCommand("time set noon");
		server.runCommand("weather clear");
		// A floor that never rotates, with three strips on it: grass, sand and stone.
		server.runCommand("fill -9 %d -9 9 %d 9 minecraft:stone".formatted(Y - 1, Y - 1));
		server.runCommand("fill -9 %d -9 9 %d 9 minecraft:oak_planks".formatted(Y, Y));
		server.runCommand("fill -6 %d -6 -3 %d 6 minecraft:grass_block".formatted(Y, Y));
		server.runCommand("fill -1 %d -6 1 %d 6 minecraft:sand".formatted(Y, Y));
		server.runCommand("fill 3 %d -6 6 %d 6 minecraft:stone".formatted(Y, Y));
		server.runCommand("setblock 0 %d 0 minecraft:barrier".formatted(Y + 5));
		server.runCommand("tp @a 0.5 %d 0.5 0 90".formatted(Y + 6));
	}

	private static String installPack(ClientGameTestContext context, Path pack) {
		context.runOnClient(mc -> {
			Path target = mc.getResourcePackDirectory().resolve(pack.getFileName().toString());
			try {
				Files.createDirectories(target.getParent());
				Files.copy(pack, target, StandardCopyOption.REPLACE_EXISTING);
			} catch (IOException e) {
				throw new UncheckedIOException(e);
			}
		});
		return "file/" + pack.getFileName();
	}

	private static String installDemoPack(ClientGameTestContext context) {
		String name = "BaseSafe-demo-arrows";
		List<String> files = List.of("pack.mcmeta", "assets/minecraft/textures/block/sand.png",
				"assets/minecraft/textures/block/stone.png", "assets/minecraft/textures/block/grass_block_top.png");
		context.runOnClient(mc -> {
			Path dir = mc.getResourcePackDirectory().resolve(name);
			for (String file : files) {
				try (InputStream in = RotationTest.class.getResourceAsStream("/basesafe-demo/" + file)) {
					if (in == null) {
						throw new AssertionError("missing test resource " + file);
					}
					Path target = dir.resolve(file);
					Files.createDirectories(target.getParent());
					Files.copy(in, target, StandardCopyOption.REPLACE_EXISTING);
				} catch (IOException e) {
					throw new UncheckedIOException(e);
				}
			}
		});
		return "file/" + name;
	}

	/** Turns a pack on or off and waits until the game has reloaded its resources. */
	private static void setPack(ClientGameTestContext context, String id, boolean on) {
		AtomicReference<CompletableFuture<Void>> reload = new AtomicReference<>();
		context.runOnClient(mc -> {
			PackRepository repo = mc.getResourcePackRepository();
			repo.reload();
			Pack found = repo.getPack(id);
			if (found == null) {
				throw new AssertionError("The game did not find " + id + ", available: " + repo.getAvailableIds());
			}
			if (on && !found.getCompatibility().isCompatible()) {
				throw new AssertionError(id + " is marked " + found.getCompatibility() + " on this version");
			}
			boolean changed = on ? repo.addPack(id) : repo.removePack(id);
			if (!changed) {
				throw new AssertionError("Could not " + (on ? "enable " : "disable ") + id);
			}
			reload.set(mc.reloadResourcePacks());
		});
		context.waitFor(mc -> reload.get().isDone() && !GameImpl.loading(mc), 20 * 120);
		reload.get().join();
		log((on ? "enabled " : "disabled ") + id);
	}

	private static String sha1(byte[] data) {
		try {
			return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-1").digest(data));
		} catch (NoSuchAlgorithmException e) {
			throw new IllegalStateException(e);
		}
	}

	private static void log(String message) {
		System.out.println("[BaseSafe test] " + message);
	}
}
